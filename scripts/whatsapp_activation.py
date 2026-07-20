#!/usr/bin/env python3
"""Issue or verify exact customer-bound WhatsApp activation receipts."""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import stat
import sys
from pathlib import Path

SERVICE_ROOT = Path(__file__).resolve().parents[1] / "services/a1_whatsapp_bridge"
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from a1_whatsapp_bridge import __version__  # noqa: E402
from a1_whatsapp_bridge.activation import (  # noqa: E402
    MAX_VALIDITY,
    PRODUCTION_EVIDENCE,
    REGISTRATION_EVIDENCE,
    SAFE_PROFILE,
    ActivationError,
    canonical_json,
    load_activation,
    read_trusted_file,
    trusted_file_sha256,
)
from a1_whatsapp_bridge.registry import RegistryError, load_registry, read_private_file  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import (  # noqa: E402
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


class IssueError(ValueError):
    """The requested activation receipt cannot be safely issued."""


def _path(value: str) -> Path:
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        raise argparse.ArgumentTypeError("path must be absolute")
    return candidate


def _utc(value: str, *, label: str) -> dt.datetime:
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise IssueError(f"{label} is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise IssueError(f"{label} must include a timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    if value != normalized.isoformat().replace("+00:00", "Z"):
        raise IssueError(f"{label} must be canonical UTC")
    return normalized


def _parse_evidence(values: list[str], expected: set[str]) -> dict[str, str]:
    paths: dict[str, Path] = {}
    for value in values:
        key, separator, path_text = value.partition("=")
        if not separator or key in paths or key not in expected:
            raise IssueError("activation evidence must be unique KEY=/absolute/path entries from the exact scope")
        paths[key] = _path(path_text)
    if set(paths) != expected:
        raise IssueError(f"activation evidence is incomplete; expected {sorted(expected)}")
    return {key: trusted_file_sha256(path, label=f"WhatsApp activation evidence {key}") for key, path in paths.items()}


def _private_key(path: Path) -> Ed25519PrivateKey:
    try:
        payload = read_private_file(path, label="WhatsApp activation private key", maximum_bytes=128 * 1024)
        key = serialization.load_pem_private_key(payload, password=None)
    except (RegistryError, TypeError, ValueError) as exc:
        raise IssueError("WhatsApp activation private key is invalid or unavailable") from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise IssueError("WhatsApp activation private key is not Ed25519")
    return key


def _write_new_owner_file(path: Path, payload: bytes) -> None:
    candidate = Path(path).expanduser()
    if not candidate.is_absolute() or candidate.exists() or candidate.is_symlink():
        raise IssueError("activation output must be a new absolute path")
    try:
        parent = os.lstat(candidate.parent)
    except OSError as exc:
        raise IssueError("activation output parent is unavailable") from exc
    if (
        not stat.S_ISDIR(parent.st_mode)
        or stat.S_ISLNK(parent.st_mode)
        or parent.st_uid != os.geteuid()
        or stat.S_IMODE(parent.st_mode) & 0o077
    ):
        raise IssueError("activation output parent must be owner-only")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(candidate, flags, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(candidate, 0o600)
    except OSError as exc:
        raise IssueError("activation receipt could not be written") from exc


def issue(args: argparse.Namespace) -> dict[str, object]:
    registry = load_registry(args.registry)
    contract_sha256 = trusted_file_sha256(args.contract, label="WhatsApp API contract")
    if args.bridge_version != __version__:
        raise IssueError("requested bridge version does not match the installed issuer")
    if not SAFE_PROFILE.fullmatch(args.customer_profile_id):
        raise IssueError("customer profile ID is invalid")
    if args.peer_uid < 1:
        raise IssueError("reverse-proxy peer UID must be positive")
    issued_at = _utc(args.issued_at, label="issued_at")
    expires_at = _utc(args.expires_at, label="expires_at")
    if expires_at <= issued_at or expires_at - issued_at > MAX_VALIDITY:
        raise IssueError("activation validity window is invalid")

    expected_evidence = PRODUCTION_EVIDENCE if args.scope == "production" else REGISTRATION_EVIDENCE
    evidence = _parse_evidence(args.evidence, expected_evidence)
    private_key = _private_key(args.private_key)
    public_payload = read_trusted_file(args.public_key, label="WhatsApp activation public key")
    try:
        public_key = serialization.load_pem_public_key(public_payload)
    except (TypeError, ValueError) as exc:
        raise IssueError("WhatsApp activation public key is invalid") from exc
    if not isinstance(public_key, Ed25519PublicKey):
        raise IssueError("WhatsApp activation public key is not Ed25519")
    derived_public = private_key.public_key().public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    supplied_public = public_key.public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    if supplied_public != derived_public:
        raise IssueError("activation private and public keys do not match")

    body = {
        "schema_version": 1,
        "status": "APPROVED_PRODUCTION" if args.scope == "production" else "APPROVED_REGISTRATION_ONLY",
        "scope": args.scope,
        "customer_profile_id": args.customer_profile_id,
        "business_account_id": registry.business_account_id,
        "phone_number_id": registry.phone_number_id,
        "identity_registry_sha256": registry.sha256,
        "contract_sha256": contract_sha256,
        "bridge_version": args.bridge_version,
        "peer_uid": args.peer_uid,
        "issued_at": args.issued_at,
        "expires_at": args.expires_at,
        "evidence": dict(sorted(evidence.items())),
    }
    receipt = {
        "body": body,
        "public_key_sha256": hashlib.sha256(derived_public).hexdigest(),
        "signature_algorithm": "Ed25519",
        "signature_base64": base64.b64encode(private_key.sign(canonical_json(body))).decode("ascii"),
    }
    encoded = canonical_json(receipt) + b"\n"
    _write_new_owner_file(args.output, encoded)
    load_activation(
        args.output,
        args.public_key,
        registry=registry,
        contract_sha256=contract_sha256,
        bridge_version=args.bridge_version,
        required_scope=args.scope,
        expected_peer_uid=args.peer_uid,
        now=issued_at,
    )
    return {
        "output": str(args.output),
        "receipt_sha256": hashlib.sha256(encoded).hexdigest(),
        "scope": args.scope,
        "status": "ISSUED_AND_VERIFIED",
    }


def check(args: argparse.Namespace) -> dict[str, object]:
    registry = load_registry(args.registry)
    contract_sha256 = trusted_file_sha256(args.contract, label="WhatsApp API contract")
    activation = load_activation(
        args.receipt,
        args.public_key,
        registry=registry,
        contract_sha256=contract_sha256,
        bridge_version=args.bridge_version,
        required_scope=args.scope,
        expected_peer_uid=args.peer_uid,
    )
    return {
        "customer_profile_id": activation.customer_profile_id,
        "receipt_sha256": activation.receipt_sha256,
        "scope": activation.scope,
        "status": "PASS",
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="whatsapp_activation.py")
    commands = parser.add_subparsers(dest="command", required=True)
    issue_parser = commands.add_parser("issue")
    issue_parser.add_argument("--scope", choices=("registration", "production"), required=True)
    issue_parser.add_argument("--registry", type=_path, required=True)
    issue_parser.add_argument("--contract", type=_path, required=True)
    issue_parser.add_argument("--private-key", type=_path, required=True)
    issue_parser.add_argument("--public-key", type=_path, required=True)
    issue_parser.add_argument("--output", type=_path, required=True)
    issue_parser.add_argument("--customer-profile-id", required=True)
    issue_parser.add_argument("--peer-uid", type=int, required=True)
    issue_parser.add_argument("--bridge-version", default=__version__)
    issue_parser.add_argument("--issued-at", required=True)
    issue_parser.add_argument("--expires-at", required=True)
    issue_parser.add_argument("--evidence", action="append", default=[], metavar="KEY=/ABSOLUTE/PATH")

    check_parser = commands.add_parser("check")
    check_parser.add_argument("--scope", choices=("registration", "production"), required=True)
    check_parser.add_argument("--registry", type=_path, required=True)
    check_parser.add_argument("--contract", type=_path, required=True)
    check_parser.add_argument("--public-key", type=_path, required=True)
    check_parser.add_argument("--receipt", type=_path, required=True)
    check_parser.add_argument("--peer-uid", type=int, required=True)
    check_parser.add_argument("--bridge-version", default=__version__)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = issue(args) if args.command == "issue" else check(args)
    except (ActivationError, IssueError, RegistryError) as exc:
        print(f"WhatsApp activation failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
