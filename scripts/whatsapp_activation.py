#!/usr/bin/env python3
"""Issue and validate exact customer-bound WhatsApp activation receipts."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVICE_ROOT = ROOT / "services/a1_whatsapp_bridge"
for candidate in (ROOT, SERVICE_ROOT):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from a1_whatsapp_bridge import __version__  # noqa: E402
from a1_whatsapp_bridge.activation import (  # noqa: E402
    MAX_COMPONENT_BUNDLE_BYTES,
    MAX_VALIDITY,
    Activation,
    ActivationError,
    ComponentReleaseBinding,
    ReleaseBinding,
    generate_keypair,
    issue_activation,
    load_activation,
    read_trusted_file,
    release_binding_from_tuple,
    trusted_file_sha256,
)
from a1_whatsapp_bridge.registry import IdentityRegistry, RegistryError, load_registry, read_private_file  # noqa: E402
from a1_whatsapp_bridge.strict import StrictJSONError, strict_json_loads  # noqa: E402

from scripts.a1_release_tuple import A1ReleaseTupleError, validate_tuple  # noqa: E402
from scripts.component_release import ComponentReleaseError, validate_bundle  # noqa: E402

DEFAULT_CONTRACT = ROOT / "data/governance/whatsapp_cloud_api_contract_v1.json"
DEFAULT_RELEASE_TUPLE = ROOT / "release/a1-suite-release-tuple.json"
DEFAULT_RELEASE_PUBLIC_KEY = ROOT / "release/a1-suite-successor-ed25519-public.pem"
DEFAULT_COMPONENT_POLICY = Path("data/governance/whatsapp_component_bundle_policy_v1.json")


class IssueError(ValueError):
    """The requested activation receipt cannot be safely issued or checked."""


@dataclass(frozen=True)
class RuntimeBinding:
    registry: IdentityRegistry
    contract_sha256: str
    release: ReleaseBinding
    component_release: ComponentReleaseBinding | None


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
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    if value != normalized.isoformat().replace("+00:00", "Z"):
        raise argparse.ArgumentTypeError("timestamp must be canonical UTC")
    return normalized


def _bool(value: str, *, label: str) -> bool:
    normalized = value.strip().lower()
    if normalized not in {"true", "false"}:
        raise IssueError(f"{label} must be true or false")
    return normalized == "true"


def _require_contract(path: Path, *, bridge_version: str) -> str:
    payload = read_trusted_file(path, label="WhatsApp API contract")
    try:
        value = strict_json_loads(payload)
    except StrictJSONError as exc:
        raise IssueError("WhatsApp API contract is invalid") from exc
    if (
        not isinstance(value, dict)
        or value.get("schema_version") != 1
        or value.get("product") != "A1 Suite, built on Odoo Community 19"
        or value.get("component") != "a1_whatsapp_bridge"
        or value.get("component_version") != bridge_version
        or value.get("status") != "development_candidate_provider_disabled"
    ):
        raise IssueError("WhatsApp API contract identity differs from the installed bridge")
    return hashlib.sha256(payload).hexdigest()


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
        raise IssueError("validated WhatsApp A1 release binding differs from the installed tuple")
    return binding


def _component_binding(args: argparse.Namespace) -> ComponentReleaseBinding | None:
    if args.scope == "registration":
        if args.component_bundle is not None:
            raise IssueError("WhatsApp registration must not bind a production component bundle")
        return None
    if args.component_bundle is None:
        raise IssueError("WhatsApp production requires an exact signed component bundle")
    result = validate_bundle(
        args.component_bundle,
        root=args.distribution_root,
        policy_path=args.component_policy,
        require_signed_release=True,
    )
    if (
        result.get("status") != "PASS_COMPONENT_BUNDLE"
        or result.get("component") != "a1_whatsapp_bridge"
        or result.get("component_version") != args.bridge_version
        or result.get("component_distribution_ready") is not True
        or result.get("provider_enabled") is not False
        or result.get("release_status") != "signed_provider_disabled_release"
    ):
        raise IssueError("WhatsApp component bundle is not an exact signed provider-disabled release")
    return ComponentReleaseBinding(
        bundle_sha256=result["bundle_sha256"],
        component_version=result["component_version"],
        source_revision=result["source_revision"],
        source_manifest_sha256=result["source_manifest_sha256"],
        signed_tuple_sha256=result["signed_tuple_sha256"],
    )


def _binding(args: argparse.Namespace, *, now: dt.datetime | None = None) -> RuntimeBinding:
    if args.bridge_version != __version__:
        raise IssueError("requested WhatsApp bridge version differs from the installed issuer")
    registry = load_registry(args.registry)
    contract_sha256 = _require_contract(args.contract, bridge_version=args.bridge_version)
    release = _release_binding(args, now=now)
    component_release = _component_binding(args)
    return RuntimeBinding(
        registry=registry,
        contract_sha256=contract_sha256,
        release=release,
        component_release=component_release,
    )


def _activation(args: argparse.Namespace, *, now: dt.datetime | None = None) -> tuple[Activation, RuntimeBinding]:
    binding = _binding(args, now=now)
    component_sha256 = None
    if args.component_bundle is not None:
        component_sha256 = trusted_file_sha256(
            args.component_bundle,
            label="WhatsApp signed component bundle",
            maximum=MAX_COMPONENT_BUNDLE_BYTES,
        )
    activation = load_activation(
        args.receipt,
        args.activation_public_key,
        registry=binding.registry,
        contract_sha256=binding.contract_sha256,
        bridge_version=args.bridge_version,
        required_scope=args.scope,
        customer_profile_id=args.customer_profile_id,
        release=binding.release,
        evidence_dir=args.evidence_dir,
        expected_peer_uid=args.peer_uid,
        gateway_socket=args.gateway_socket,
        component_bundle_sha256=component_sha256,
        expected_component_release=binding.component_release,
        now=now,
    )
    return activation, binding


def issue(args: argparse.Namespace) -> dict[str, object]:
    if args.scope == "registration" and args.approve_registration_window is not True:
        raise IssueError("--approve-registration-window is required")
    if args.scope == "production" and args.approve_production_activation is not True:
        raise IssueError("--approve-production-activation is required")
    if not args.issued_at < args.expires_at <= args.issued_at + MAX_VALIDITY:
        raise IssueError("WhatsApp activation validity window is invalid")
    binding = _binding(args, now=args.issued_at)
    output = issue_activation(
        output=args.output,
        private_key_path=args.private_key,
        public_key_path=args.activation_public_key,
        scope=args.scope,
        registry=binding.registry,
        contract_sha256=binding.contract_sha256,
        bridge_version=args.bridge_version,
        customer_profile_id=args.customer_profile_id,
        peer_uid=args.peer_uid,
        gateway_socket=args.gateway_socket,
        release=binding.release,
        component_release=binding.component_release,
        evidence_dir=args.evidence_dir,
        issued_at=args.issued_at,
        expires_at=args.expires_at,
    )
    args.receipt = output
    activation, _binding_again = _activation(args, now=args.issued_at)
    return {
        "status": "PASS_WHATSAPP_PRODUCTION_ACTIVATION_ISSUED"
        if args.scope == "production"
        else "PASS_WHATSAPP_REGISTRATION_ACTIVATION_ISSUED",
        "scope": activation.scope,
        "receipt_sha256": activation.receipt_sha256,
        "production_enabled": activation.production_enabled,
        "identifiers_emitted": False,
        "secrets_emitted": False,
    }


def check(args: argparse.Namespace) -> dict[str, object]:
    activation, binding = _activation(args)
    return {
        "status": "PASS_WHATSAPP_PRODUCTION_ACTIVATION"
        if args.scope == "production"
        else "PASS_WHATSAPP_REGISTRATION_ACTIVATION",
        "scope": activation.scope,
        "identity_count": len(binding.registry.identities),
        "receipt_sha256": activation.receipt_sha256,
        "production_enabled": activation.production_enabled,
        "identifiers_emitted": False,
        "secrets_emitted": False,
    }


def _required_env(environment: dict[str, str], name: str) -> str:
    value = environment.get(name, "").strip()
    if not value:
        raise IssueError(f"{name} is required for WhatsApp activation")
    return value


def _secret(path: Path, *, label: str, minimum: int, maximum: int) -> bytes:
    payload = read_private_file(path, label=label, maximum_bytes=maximum).rstrip(b"\r\n")
    if not minimum <= len(payload) <= maximum or any(character in payload for character in (b"\x00", b"\n", b"\r")):
        raise IssueError(f"{label} is invalid")
    return payload


def _env_namespace(
    args: argparse.Namespace,
    environment: dict[str, str],
) -> argparse.Namespace:
    runtime_mode = environment.get("A1_WHATSAPP_RUNTIME_MODE", "").strip()
    if runtime_mode != args.scope:
        raise IssueError("WhatsApp system service runtime mode differs from the requested scope")
    if _bool(environment.get("A1_WHATSAPP_ALLOW_DEVELOPMENT_RUNTIME", "false"), label="development runtime"):
        raise IssueError("WhatsApp development runtime override is forbidden")
    if _bool(environment.get("A1_WHATSAPP_PRODUCTION_ENABLED", "false"), label="deprecated production boolean"):
        raise IssueError("direct WhatsApp production booleans are not authoritative")
    try:
        peer_uid = int(_required_env(environment, "A1_WHATSAPP_REVERSE_PROXY_UID"))
    except ValueError as exc:
        raise IssueError("A1_WHATSAPP_REVERSE_PROXY_UID must be an integer") from exc
    values = {
        "scope": args.scope,
        "distribution_root": args.distribution_root,
        "extracted_source": args.extracted_source,
        "registry": _path(_required_env(environment, "A1_WHATSAPP_REGISTRY")),
        "contract": _path(_required_env(environment, "A1_WHATSAPP_CONTRACT")),
        "release_tuple": _path(_required_env(environment, "A1_WHATSAPP_RELEASE_TUPLE")),
        "release_public_key": _path(_required_env(environment, "A1_WHATSAPP_RELEASE_PUBLIC_KEY")),
        "component_policy": DEFAULT_COMPONENT_POLICY,
        "component_bundle": None,
        "receipt": _path(_required_env(environment, "A1_WHATSAPP_ACTIVATION")),
        "activation_public_key": _path(_required_env(environment, "A1_WHATSAPP_ACTIVATION_PUBLIC_KEY")),
        "evidence_dir": _path(_required_env(environment, "A1_WHATSAPP_EVIDENCE_DIR")),
        "customer_profile_id": _required_env(environment, "A1_WHATSAPP_CUSTOMER_PROFILE_ID"),
        "peer_uid": peer_uid,
        "gateway_socket": None,
        "bridge_version": __version__,
    }
    if args.scope == "production":
        values["component_bundle"] = _path(_required_env(environment, "A1_WHATSAPP_COMPONENT_BUNDLE"))
        values["gateway_socket"] = _required_env(environment, "A1_COPILOT_GATEWAY_SOCKET")
    return argparse.Namespace(**values)


def validate_env(
    args: argparse.Namespace,
    environment: dict[str, str] | None = None,
) -> dict[str, object]:
    source = dict(os.environ if environment is None else environment)
    runtime = _env_namespace(args, source)
    activation, binding = _activation(runtime)
    _secret(
        _path(_required_env(source, "A1_WHATSAPP_VERIFY_TOKEN_FILE")),
        label="WhatsApp verify token",
        minimum=16,
        maximum=512,
    )
    if args.scope == "production":
        _secret(
            _path(_required_env(source, "A1_WHATSAPP_APP_SECRET_FILE")),
            label="WhatsApp app secret",
            minimum=16,
            maximum=16_384,
        )
        _secret(
            _path(_required_env(source, "A1_WHATSAPP_ACCESS_TOKEN_FILE")),
            label="WhatsApp access token",
            minimum=16,
            maximum=16_384,
        )
        database = _path(_required_env(source, "A1_WHATSAPP_DATABASE"))
        if database.is_symlink() or not database.parent.is_dir():
            raise IssueError("WhatsApp inbox database path is unsafe")
    return {
        "status": "PASS_WHATSAPP_PRODUCTION_PREFLIGHT"
        if args.scope == "production"
        else "PASS_WHATSAPP_REGISTRATION_PREFLIGHT",
        "scope": activation.scope,
        "identity_count": len(binding.registry.identities),
        "receipt_sha256": activation.receipt_sha256,
        "production_enabled": activation.production_enabled,
        "identifiers_emitted": False,
        "secrets_emitted": False,
    }


def _add_binding(parser: argparse.ArgumentParser, *, receipt: bool) -> None:
    parser.add_argument("--scope", choices=("registration", "production"), required=True)
    parser.add_argument("--distribution-root", type=_path, default=ROOT)
    parser.add_argument("--release-tuple", type=_path, default=DEFAULT_RELEASE_TUPLE)
    parser.add_argument("--release-public-key", type=_path, default=DEFAULT_RELEASE_PUBLIC_KEY)
    parser.add_argument("--component-policy", type=Path, default=DEFAULT_COMPONENT_POLICY)
    parser.add_argument("--component-bundle", type=_path)
    parser.add_argument("--extracted-source", action="store_true")
    parser.add_argument("--registry", type=_path, required=True)
    parser.add_argument("--contract", type=_path, default=DEFAULT_CONTRACT)
    parser.add_argument("--customer-profile-id", required=True)
    parser.add_argument("--peer-uid", type=int, required=True)
    parser.add_argument("--gateway-socket")
    parser.add_argument("--evidence-dir", type=_path, required=True)
    parser.add_argument("--activation-public-key", type=_path, required=True)
    parser.add_argument("--bridge-version", default=__version__)
    if receipt:
        parser.add_argument("--receipt", type=_path, required=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="whatsapp_activation.py")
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
    issue_parser.add_argument("--approve-registration-window", action="store_true")
    issue_parser.add_argument("--approve-production-activation", action="store_true")

    validate_parser = commands.add_parser("validate")
    _add_binding(validate_parser, receipt=True)

    env_parser = commands.add_parser("validate-env")
    env_parser.add_argument("--scope", choices=("registration", "production"), required=True)
    env_parser.add_argument("--distribution-root", type=_path, default=ROOT)
    env_parser.add_argument("--extracted-source", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "keygen":
            private, public = generate_keypair(args.private_key, args.public_key)
            result: dict[str, object] = {
                "status": "PASS_WHATSAPP_ACTIVATION_KEYGEN",
                "private_key": str(private),
                "public_key": str(public),
            }
        elif args.command == "issue":
            result = issue(args)
        elif args.command == "validate":
            result = check(args)
        else:
            result = validate_env(args)
    except (
        A1ReleaseTupleError,
        ActivationError,
        ComponentReleaseError,
        IssueError,
        RegistryError,
        OSError,
    ) as exc:
        print(json.dumps({"status": "FAIL_CLOSED", "reason": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
