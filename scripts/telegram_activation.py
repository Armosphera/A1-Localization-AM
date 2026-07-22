#!/usr/bin/env python3
"""Issue and validate exact customer-bound Telegram production activation."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVICE_ROOT = ROOT / "services/a1_telegram_bridge"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SERVICE_ROOT))

from a1_telegram_bridge import __version__  # noqa: E402
from a1_telegram_bridge.activation import (  # noqa: E402
    MAX_VALIDITY,
    Activation,
    ActivationError,
    ReleaseBinding,
    features_for_registry,
    generate_keypair,
    issue_activation,
    load_activation,
    registry_sha256,
    release_binding_from_tuple,
    token_bot_id,
    validate_contract,
)
from a1_telegram_bridge.registry import RegistryError, load_registry  # noqa: E402
from a1_telegram_bridge.secure_state import (  # noqa: E402
    Pseudonymizer,
    SecureStateError,
    ensure_owner_directory,
    read_secret_text,
)

from scripts.a1_release_tuple import A1ReleaseTupleError, validate_tuple  # noqa: E402

DEFAULT_CONTRACT = ROOT / "data/governance/telegram_bridge_contract_v1.json"
DEFAULT_RELEASE_TUPLE = ROOT / "release/a1-suite-release-tuple.json"
DEFAULT_RELEASE_PUBLIC_KEY = ROOT / "release/a1-suite-successor-ed25519-public.pem"
SAFE_DATABASE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}\Z")


class IssueError(ValueError):
    """The requested Telegram activation cannot be safely issued or checked."""


@dataclass(frozen=True)
class RuntimeBinding:
    registry: dict
    token: str
    bot_id: int
    registry_sha256: str
    contract_sha256: str
    release: ReleaseBinding
    features: dict[str, bool]


def _path(value: str) -> Path:
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        raise argparse.ArgumentTypeError("path must be absolute")
    return candidate


def _utc(value: str) -> dt.datetime:
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("timestamp must be ISO-8601 with a timezone") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("timestamp must include a timezone")
    return parsed.astimezone(dt.timezone.utc).replace(microsecond=0)


def _bool(value: str, *, label: str) -> bool:
    normalized = value.strip().lower()
    if normalized not in {"true", "false"}:
        raise IssueError(f"{label} must be true or false")
    return normalized == "true"


def _release_binding(args: argparse.Namespace, *, now: dt.datetime | None = None) -> ReleaseBinding:
    value = validate_tuple(
        root=args.distribution_root,
        tuple_path=args.release_tuple,
        public_key_path=args.release_public_key,
        extracted_source=args.extracted_source,
        now=now,
    )
    body = value["body"]
    binding = release_binding_from_tuple(args.release_tuple)
    expected = ReleaseBinding(
        tuple_sha256=hashlib.sha256(args.release_tuple.read_bytes()).hexdigest(),
        version=body["version"],
        source_revision=body["source_revision"],
        source_manifest_sha256=body["source_manifest_sha256"],
    )
    if binding != expected:
        raise IssueError("validated Telegram release binding differs from the installed tuple")
    return binding


def _binding(args: argparse.Namespace, *, now: dt.datetime | None = None) -> RuntimeBinding:
    registry = load_registry(args.registry)
    if not registry:
        raise IssueError("Telegram registry contains no admitted identities")
    token = read_secret_text(args.bot_token_file, label="Telegram bot token")
    bot_id = token_bot_id(token)
    contract_sha256 = validate_contract(args.contract, bridge_version=args.bridge_version)
    release = _release_binding(args, now=now)
    features = features_for_registry(registry, voice_enabled=args.voice_enabled)
    return RuntimeBinding(
        registry=registry,
        token=token,
        bot_id=bot_id,
        registry_sha256=registry_sha256(args.registry),
        contract_sha256=contract_sha256,
        release=release,
        features=features,
    )


def _activation(args: argparse.Namespace, *, now: dt.datetime | None = None) -> tuple[Activation, RuntimeBinding]:
    binding = _binding(args, now=now)
    activation = load_activation(
        args.receipt,
        args.activation_public_key,
        customer_profile_id=args.customer_profile_id,
        bot_id=binding.bot_id,
        identity_registry_sha256=binding.registry_sha256,
        contract_sha256=binding.contract_sha256,
        bridge_version=args.bridge_version,
        audit_retention_days=args.audit_retention_days,
        gateway_socket=args.gateway_socket,
        features=binding.features,
        release=binding.release,
        evidence_dir=args.evidence_dir,
        now=now,
    )
    return activation, binding


def _loopback_url(value: str, *, label: str) -> None:
    parsed = urllib.parse.urlsplit(value)
    if (
        parsed.scheme not in {"http", "https"}
        or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise IssueError(f"{label} must be a credential-free loopback URL")


def _runtime_path(value: str, *, label: str) -> Path:
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        raise IssueError(f"{label} must be an absolute path")
    return candidate


def _production_runtime_checks(args: argparse.Namespace, binding: RuntimeBinding, environment: dict[str, str]) -> None:
    ensure_owner_directory(args.state_dir)
    Pseudonymizer.from_file(args.audit_key_file)
    if binding.features["reporting"] or binding.features["tasks"]:
        odoo_url = environment.get("A1_BRIDGE_ODOO_URL", "").strip()
        odoo_db = environment.get("A1_BRIDGE_ODOO_DB", "").strip()
        odoo_key = environment.get("A1_BRIDGE_ODOO_APIKEY_FILE", "").strip()
        _loopback_url(odoo_url, label="Telegram Odoo endpoint")
        if SAFE_DATABASE.fullmatch(odoo_db) is None or not odoo_key:
            raise IssueError("Telegram reporting/tasks require an exact local Odoo database and key file")
        read_secret_text(_runtime_path(odoo_key, label="Telegram Odoo API key"), label="Telegram Odoo API key")
    if binding.features["voice"]:
        for variable, label in (
            ("A1_BRIDGE_STT_URL", "Telegram STT endpoint"),
            ("A1_BRIDGE_TTS_URL", "Telegram TTS endpoint"),
            ("A1_BRIDGE_STT_GUARD_URL", "Telegram STT guard endpoint"),
        ):
            _loopback_url(environment.get(variable, "").strip(), label=label)
        if environment.get("A1_BRIDGE_STT_GUARD_MODE", "").strip() != "enforce":
            raise IssueError("Telegram production voice requires enforced transcript guarding")


def issue(args: argparse.Namespace) -> dict[str, object]:
    if args.approve_production_activation is not True:
        raise IssueError("--approve-production-activation is required")
    if args.bridge_version != __version__:
        raise IssueError("requested Telegram bridge version differs from the installed issuer")
    issued_at = args.issued_at
    expires_at = args.expires_at
    if not issued_at < expires_at <= issued_at + MAX_VALIDITY:
        raise IssueError("Telegram activation validity window is invalid")
    binding = _binding(args, now=issued_at)
    output = issue_activation(
        output=args.output,
        private_key_path=args.private_key,
        public_key_path=args.activation_public_key,
        customer_profile_id=args.customer_profile_id,
        bot_id=binding.bot_id,
        identity_registry_sha256=binding.registry_sha256,
        contract_sha256=binding.contract_sha256,
        bridge_version=args.bridge_version,
        audit_retention_days=args.audit_retention_days,
        gateway_socket=args.gateway_socket,
        features=binding.features,
        release=binding.release,
        evidence_dir=args.evidence_dir,
        issued_at=issued_at,
        expires_at=expires_at,
    )
    activation = load_activation(
        output,
        args.activation_public_key,
        customer_profile_id=args.customer_profile_id,
        bot_id=binding.bot_id,
        identity_registry_sha256=binding.registry_sha256,
        contract_sha256=binding.contract_sha256,
        bridge_version=args.bridge_version,
        audit_retention_days=args.audit_retention_days,
        gateway_socket=args.gateway_socket,
        features=binding.features,
        release=binding.release,
        evidence_dir=args.evidence_dir,
        now=issued_at,
    )
    return {
        "status": "PASS_TELEGRAM_PRODUCTION_ACTIVATION_ISSUED",
        "receipt_sha256": activation.receipt_sha256,
        "production_enabled": True,
        "identifiers_emitted": False,
    }


def check(args: argparse.Namespace) -> dict[str, object]:
    activation, binding = _activation(args)
    return {
        "status": "PASS_TELEGRAM_PRODUCTION_ACTIVATION",
        "identity_count": len(binding.registry),
        "receipt_sha256": activation.receipt_sha256,
        "production_enabled": True,
        "voice_enabled": activation.features["voice"],
        "identifiers_emitted": False,
    }


def _required_env(environment: dict[str, str], name: str) -> str:
    value = environment.get(name, "").strip()
    if not value:
        raise IssueError(f"{name} is required for Telegram production")
    return value


def _env_namespace(args: argparse.Namespace, environment: dict[str, str]) -> argparse.Namespace:
    if environment.get("A1_TELEGRAM_RUNTIME_MODE", "").strip() != "production":
        raise IssueError("Telegram system service requires production runtime mode")
    if _bool(environment.get("A1_TELEGRAM_ALLOW_DEVELOPMENT_RUNTIME", "false"), label="development runtime"):
        raise IssueError("Telegram development runtime override is forbidden in production")
    if _bool(environment.get("A1_TELEGRAM_ALLOW_ENV_SECRETS_FOR_DEVELOPMENT", "false"), label="environment secrets"):
        raise IssueError("Telegram environment-secret override is forbidden in production")
    if _bool(environment.get("A1_TELEGRAM_PRODUCTION_ENABLED", "false"), label="deprecated production boolean"):
        raise IssueError("direct Telegram production booleans are not authoritative")
    values = {
        "distribution_root": args.distribution_root,
        "extracted_source": args.extracted_source,
        "receipt": _path(_required_env(environment, "A1_TELEGRAM_ACTIVATION_RECEIPT")),
        "activation_public_key": _path(_required_env(environment, "A1_TELEGRAM_ACTIVATION_PUBLIC_KEY")),
        "evidence_dir": _path(_required_env(environment, "A1_TELEGRAM_EVIDENCE_DIR")),
        "customer_profile_id": _required_env(environment, "A1_TELEGRAM_CUSTOMER_PROFILE_ID"),
        "bot_token_file": _path(_required_env(environment, "A1_TELEGRAM_BOT_TOKEN_FILE")),
        "registry": _path(_required_env(environment, "A1_TELEGRAM_REGISTRY")),
        "contract": _path(_required_env(environment, "A1_TELEGRAM_CONTRACT")),
        "release_tuple": _path(_required_env(environment, "A1_TELEGRAM_RELEASE_TUPLE")),
        "release_public_key": _path(_required_env(environment, "A1_TELEGRAM_RELEASE_PUBLIC_KEY")),
        "bridge_version": __version__,
        "audit_retention_days": int(_required_env(environment, "A1_TELEGRAM_AUDIT_RETENTION_DAYS")),
        "gateway_socket": _required_env(environment, "A1_COPILOT_GATEWAY_SOCKET"),
        "voice_enabled": _bool(_required_env(environment, "A1_TELEGRAM_VOICE_ENABLED"), label="voice feature"),
        "state_dir": _path(_required_env(environment, "A1_TELEGRAM_STATE_DIR")),
        "audit_key_file": _path(_required_env(environment, "A1_TELEGRAM_AUDIT_KEY_FILE")),
    }
    return argparse.Namespace(**values)


def validate_env(args: argparse.Namespace, environment: dict[str, str] | None = None) -> dict[str, object]:
    source = dict(os.environ if environment is None else environment)
    try:
        runtime = _env_namespace(args, source)
    except ValueError as exc:
        raise IssueError("Telegram production environment contains an invalid numeric value") from exc
    activation, binding = _activation(runtime)
    _production_runtime_checks(runtime, binding, source)
    return {
        "status": "PASS_TELEGRAM_PRODUCTION_PREFLIGHT",
        "identity_count": len(binding.registry),
        "receipt_sha256": activation.receipt_sha256,
        "production_enabled": True,
        "voice_enabled": activation.features["voice"],
        "identifiers_emitted": False,
        "secrets_emitted": False,
    }


def _add_binding(parser: argparse.ArgumentParser, *, receipt: bool) -> None:
    parser.add_argument("--distribution-root", type=_path, default=ROOT)
    parser.add_argument("--release-tuple", type=_path, default=DEFAULT_RELEASE_TUPLE)
    parser.add_argument("--release-public-key", type=_path, default=DEFAULT_RELEASE_PUBLIC_KEY)
    parser.add_argument("--extracted-source", action="store_true")
    parser.add_argument("--registry", type=_path, required=True)
    parser.add_argument("--bot-token-file", type=_path, required=True)
    parser.add_argument("--contract", type=_path, default=DEFAULT_CONTRACT)
    parser.add_argument("--customer-profile-id", required=True)
    parser.add_argument("--bridge-version", default=__version__)
    parser.add_argument("--audit-retention-days", type=int, required=True)
    parser.add_argument("--gateway-socket", required=True)
    parser.add_argument("--voice-enabled", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--evidence-dir", type=_path, required=True)
    parser.add_argument("--activation-public-key", type=_path, required=True)
    if receipt:
        parser.add_argument("--receipt", type=_path, required=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="telegram_activation.py")
    commands = parser.add_subparsers(dest="command", required=True)
    keygen = commands.add_parser("keygen")
    keygen.add_argument("--private-key", type=_path, required=True)
    keygen.add_argument("--public-key", type=_path, required=True)
    issue_parser = commands.add_parser("issue")
    _add_binding(issue_parser, receipt=False)
    issue_parser.add_argument("--private-key", type=_path, required=True)
    issue_parser.add_argument("--output", type=_path, required=True)
    issue_parser.add_argument("--issued-at", type=_utc, required=True)
    issue_parser.add_argument("--expires-at", type=_utc, required=True)
    issue_parser.add_argument("--approve-production-activation", action="store_true")
    validate_parser = commands.add_parser("validate")
    _add_binding(validate_parser, receipt=True)
    env_parser = commands.add_parser("validate-env")
    env_parser.add_argument("--distribution-root", type=_path, default=ROOT)
    env_parser.add_argument("--extracted-source", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "keygen":
            private, public = generate_keypair(args.private_key, args.public_key)
            result: dict[str, object] = {
                "status": "PASS_TELEGRAM_ACTIVATION_KEYGEN",
                "private_key": str(private),
                "public_key": str(public),
            }
        elif args.command == "issue":
            result = issue(args)
        elif args.command == "validate":
            result = check(args)
        else:
            result = validate_env(args)
    except (A1ReleaseTupleError, ActivationError, IssueError, RegistryError, SecureStateError, OSError) as exc:
        print(json.dumps({"status": "FAIL_CLOSED", "reason": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
