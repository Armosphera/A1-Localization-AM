"""Signed, customer-bound activation receipts for the WhatsApp bridge."""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .registry import IdentityRegistry, RegistryError, read_private_file
from .strict import StrictJSONError, exact_keys, strict_json_loads

SHA256 = re.compile(r"[0-9a-f]{64}\Z")
SAFE_PROFILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,127}\Z")
MAX_RECEIPT_BYTES = 128 * 1024
MAX_TRUSTED_FILE_BYTES = 512 * 1024
MAX_VALIDITY = dt.timedelta(days=366)
ROOT_KEYS = {"body", "public_key_sha256", "signature_algorithm", "signature_base64"}
BODY_KEYS = {
    "schema_version",
    "status",
    "scope",
    "customer_profile_id",
    "business_account_id",
    "phone_number_id",
    "identity_registry_sha256",
    "contract_sha256",
    "bridge_version",
    "peer_uid",
    "issued_at",
    "expires_at",
    "evidence",
}
REGISTRATION_EVIDENCE = {"owner_registration_authorization_sha256"}
PRODUCTION_EVIDENCE = {
    "native_linux_runtime_sha256",
    "owner_activation_sha256",
    "privacy_retention_review_sha256",
    "release_tuple_sha256",
    "sender_allowlist_review_sha256",
    "whatsapp_business_registration_sha256",
}


class ActivationError(ValueError):
    """The bridge activation evidence is absent, invalid, stale, or out of scope."""


@dataclass(frozen=True)
class Activation:
    scope: str
    customer_profile_id: str
    business_account_id: str
    phone_number_id: str
    identity_registry_sha256: str
    contract_sha256: str
    bridge_version: str
    peer_uid: int
    issued_at: dt.datetime
    expires_at: dt.datetime
    receipt_sha256: str

    @property
    def production_enabled(self) -> bool:
        return self.scope == "production"


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def read_trusted_file(path: Path, *, label: str, maximum: int = MAX_TRUSTED_FILE_BYTES) -> bytes:
    candidate = Path(path).expanduser()
    if not candidate.is_absolute() or candidate.is_symlink():
        raise ActivationError(f"{label} path is unsafe")
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(candidate, flags)
    except OSError as exc:
        raise ActivationError(f"{label} is unavailable") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid not in {0, os.geteuid()}
            or stat.S_IMODE(before.st_mode) & 0o022
            or not 0 < before.st_size <= maximum
        ):
            raise ActivationError(f"{label} ownership, permissions, or size are unsafe")
        chunks: list[bytes] = []
        remaining = maximum + 1
        while remaining:
            chunk = os.read(descriptor, min(64 * 1024, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        payload = b"".join(chunks)
        after = os.fstat(descriptor)
        before_identity = (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
        after_identity = (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
        if len(payload) > maximum or before_identity != after_identity:
            raise ActivationError(f"{label} changed while it was read")
        return payload
    except OSError as exc:
        raise ActivationError(f"{label} cannot be read") from exc
    finally:
        os.close(descriptor)


def trusted_file_sha256(path: Path, *, label: str) -> str:
    return hashlib.sha256(read_trusted_file(path, label=label)).hexdigest()


def _timestamp(value: object, *, label: str) -> dt.datetime:
    if not isinstance(value, str):
        raise ActivationError(f"{label} is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ActivationError(f"{label} is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ActivationError(f"{label} lacks a timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    if value != normalized.isoformat().replace("+00:00", "Z"):
        raise ActivationError(f"{label} is not canonical UTC")
    return normalized


def _sha256(value: object, *, label: str) -> str:
    if not isinstance(value, str) or SHA256.fullmatch(value) is None or value == "0" * 64:
        raise ActivationError(f"{label} is not a populated SHA-256 digest")
    return value


def _load_public_key(path: Path) -> tuple[Ed25519PublicKey, str]:
    payload = read_trusted_file(path, label="WhatsApp activation public key")
    try:
        key = serialization.load_pem_public_key(payload)
    except (TypeError, ValueError) as exc:
        raise ActivationError("WhatsApp activation public key is invalid") from exc
    if not isinstance(key, Ed25519PublicKey):
        raise ActivationError("WhatsApp activation public key is not Ed25519")
    der = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return key, hashlib.sha256(der).hexdigest()


def load_activation(
    receipt_path: Path,
    public_key_path: Path,
    *,
    registry: IdentityRegistry,
    contract_sha256: str,
    bridge_version: str,
    required_scope: str,
    expected_peer_uid: int | None = None,
    now: dt.datetime | None = None,
) -> Activation:
    if required_scope not in {"registration", "production"}:
        raise ActivationError("required WhatsApp activation scope is invalid")
    try:
        payload = read_private_file(
            Path(receipt_path), label="WhatsApp activation receipt", maximum_bytes=MAX_RECEIPT_BYTES
        )
    except RegistryError as exc:
        raise ActivationError(str(exc)) from exc
    try:
        root = strict_json_loads(payload)
        if not isinstance(root, dict):
            raise StrictJSONError("activation receipt root must be an object")
        exact_keys(root, ROOT_KEYS, label="WhatsApp activation receipt")
        body = root.get("body")
        if not isinstance(body, dict):
            raise StrictJSONError("activation receipt body must be an object")
        exact_keys(body, BODY_KEYS, label="WhatsApp activation body")
    except StrictJSONError as exc:
        raise ActivationError(str(exc)) from exc

    if body.get("schema_version") != 1:
        raise ActivationError("WhatsApp activation schema is unsupported")
    scope = body.get("scope")
    expected_status = "APPROVED_PRODUCTION" if scope == "production" else "APPROVED_REGISTRATION_ONLY"
    if scope not in {"registration", "production"} or body.get("status") != expected_status:
        raise ActivationError("WhatsApp activation status or scope is invalid")
    if required_scope == "production" and scope != "production":
        raise ActivationError("WhatsApp production activation is not approved")

    profile = body.get("customer_profile_id")
    if not isinstance(profile, str) or SAFE_PROFILE.fullmatch(profile) is None:
        raise ActivationError("WhatsApp customer profile is invalid")
    if body.get("business_account_id") != registry.business_account_id:
        raise ActivationError("WhatsApp activation business account does not match the registry")
    if body.get("phone_number_id") != registry.phone_number_id:
        raise ActivationError("WhatsApp activation phone number does not match the registry")
    if body.get("identity_registry_sha256") != registry.sha256:
        raise ActivationError("WhatsApp activation does not bind the exact identity registry")
    _sha256(body.get("identity_registry_sha256"), label="identity_registry_sha256")
    if body.get("contract_sha256") != contract_sha256:
        raise ActivationError("WhatsApp activation does not bind the exact API contract")
    _sha256(body.get("contract_sha256"), label="contract_sha256")
    if body.get("bridge_version") != bridge_version:
        raise ActivationError("WhatsApp activation does not bind the installed bridge version")

    peer_uid = body.get("peer_uid")
    if isinstance(peer_uid, bool) or not isinstance(peer_uid, int) or peer_uid < 1:
        raise ActivationError("WhatsApp activation peer UID is invalid")
    if expected_peer_uid is not None and peer_uid != expected_peer_uid:
        raise ActivationError("WhatsApp activation peer UID does not match the expected reverse proxy")

    evidence = body.get("evidence")
    expected_evidence = PRODUCTION_EVIDENCE if scope == "production" else REGISTRATION_EVIDENCE
    if not isinstance(evidence, dict) or set(evidence) != expected_evidence:
        raise ActivationError("WhatsApp activation evidence set is incomplete or unsupported")
    for key, value in evidence.items():
        _sha256(value, label=key)

    issued_at = _timestamp(body.get("issued_at"), label="issued_at")
    expires_at = _timestamp(body.get("expires_at"), label="expires_at")
    current = now or dt.datetime.now(dt.timezone.utc)
    current = current.astimezone(dt.timezone.utc)
    if not issued_at <= current <= expires_at or expires_at - issued_at > MAX_VALIDITY:
        raise ActivationError("WhatsApp activation receipt is not currently valid")

    key, public_key_sha256 = _load_public_key(Path(public_key_path))
    if root.get("public_key_sha256") != public_key_sha256:
        raise ActivationError("WhatsApp activation public-key identity does not match")
    if root.get("signature_algorithm") != "Ed25519":
        raise ActivationError("WhatsApp activation signature algorithm is invalid")
    signature_text = root.get("signature_base64")
    if not isinstance(signature_text, str):
        raise ActivationError("WhatsApp activation signature is missing")
    try:
        signature = base64.b64decode(signature_text, validate=True)
        key.verify(signature, canonical_json(body))
    except (ValueError, InvalidSignature) as exc:
        raise ActivationError("WhatsApp activation signature is invalid") from exc

    return Activation(
        scope=scope,
        customer_profile_id=profile,
        business_account_id=registry.business_account_id,
        phone_number_id=registry.phone_number_id,
        identity_registry_sha256=registry.sha256,
        contract_sha256=contract_sha256,
        bridge_version=bridge_version,
        peer_uid=peer_uid,
        issued_at=issued_at,
        expires_at=expires_at,
        receipt_sha256=hashlib.sha256(payload).hexdigest(),
    )
