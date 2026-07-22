"""Signed, customer-bound activation receipts for the WhatsApp bridge."""

from __future__ import annotations

import base64
import contextlib
import datetime as dt
import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .registry import IdentityRegistry, RegistryError, read_private_file
from .strict import StrictJSONError, strict_json_loads

PRODUCT = "A1 Suite, built on Odoo Community 19"
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
REVISION = re.compile(r"[0-9a-f]{40}\Z")
SAFE_PROFILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,127}\Z")
MAX_RECEIPT_BYTES = 128 * 1024
MAX_TRUSTED_FILE_BYTES = 512 * 1024
MAX_COMPONENT_BUNDLE_BYTES = 64 * 1024 * 1024
MAX_VALIDITY = dt.timedelta(days=31)
MAX_CLOCK_SKEW = dt.timedelta(minutes=5)
ROOT_KEYS = {"body", "public_key_sha256", "signature_algorithm", "signature_base64"}
BODY_KEYS = {
    "schema_version",
    "status",
    "scope",
    "product",
    "production_enabled",
    "customer_profile_id",
    "business_account_id",
    "phone_number_id",
    "identity_registry_sha256",
    "contract_sha256",
    "bridge_version",
    "retention_days",
    "peer_uid",
    "gateway_socket",
    "release",
    "component_release",
    "issued_at",
    "expires_at",
    "evidence",
}
RELEASE_KEYS = {"tuple_sha256", "version", "source_revision", "source_manifest_sha256"}
COMPONENT_RELEASE_KEYS = {
    "bundle_sha256",
    "component_version",
    "source_revision",
    "source_manifest_sha256",
    "signed_tuple_sha256",
}
GATE_KEYS = {
    "schema_version",
    "gate",
    "status",
    "scope",
    "product",
    "customer_profile_id",
    "business_account_id",
    "phone_number_id",
    "identity_registry_sha256",
    "contract_sha256",
    "release_tuple_sha256",
    "component_bundle_sha256",
    "retention_days",
    "peer_uid",
    "gateway_socket",
    "source_artifact_sha256",
    "issued_at",
    "expires_at",
    "approved",
    "value_free",
}
REGISTRATION_EVIDENCE: dict[str, tuple[str, str]] = {
    "registration_window_authorization": (
        "registration-window-authorization.json",
        "APPROVE_WHATSAPP_REGISTRATION_WINDOW",
    ),
    "reverse_proxy_peer": ("reverse-proxy-peer.json", "PASS_WHATSAPP_REVERSE_PROXY_PEER"),
    "tls_reverse_proxy": ("tls-reverse-proxy.json", "PASS_WHATSAPP_TLS_REVERSE_PROXY"),
    "verify_token_store": ("verify-token-store.json", "PASS_WHATSAPP_VERIFY_TOKEN_STORE"),
}
PRODUCTION_EVIDENCE: dict[str, tuple[str, str]] = {
    "backup_restore": ("backup-restore.json", "PASS_WHATSAPP_BACKUP_RESTORE"),
    "component_release": ("component-release.json", "PASS_WHATSAPP_SIGNED_COMPONENT_RELEASE"),
    "egress_policy": ("egress-policy.json", "PASS_WHATSAPP_BOUNDED_EGRESS"),
    "native_linux_runtime": ("native-linux-runtime.json", "PASS_WHATSAPP_NATIVE_LINUX_RUNTIME"),
    "owner_activation": ("owner-activation.json", "APPROVE_WHATSAPP_PRODUCTION"),
    "privacy_retention_review": ("privacy-retention-review.json", "PASS_WHATSAPP_PRIVACY_RETENTION_REVIEW"),
    "secret_store": ("secret-store.json", "PASS_WHATSAPP_SECRET_STORE"),
    "sender_allowlist_review": ("sender-allowlist-review.json", "PASS_WHATSAPP_SENDER_ALLOWLIST_REVIEW"),
    "sidecar_certification": ("sidecar-certification.json", "PASS_WHATSAPP_SIDECAR_CERTIFICATION"),
    "tls_reverse_proxy": ("tls-reverse-proxy.json", "PASS_WHATSAPP_TLS_REVERSE_PROXY"),
    "whatsapp_business_registration": (
        "whatsapp-business-registration.json",
        "PASS_WHATSAPP_BUSINESS_REGISTRATION",
    ),
}


class ActivationError(ValueError):
    """The bridge activation evidence is absent, invalid, stale, or out of scope."""


@dataclass(frozen=True)
class ReleaseBinding:
    tuple_sha256: str
    version: str
    source_revision: str
    source_manifest_sha256: str

    def as_dict(self) -> dict[str, str]:
        return {
            "tuple_sha256": self.tuple_sha256,
            "version": self.version,
            "source_revision": self.source_revision,
            "source_manifest_sha256": self.source_manifest_sha256,
        }


@dataclass(frozen=True)
class ComponentReleaseBinding:
    bundle_sha256: str
    component_version: str
    source_revision: str
    source_manifest_sha256: str
    signed_tuple_sha256: str

    def as_dict(self) -> dict[str, str]:
        return {
            "bundle_sha256": self.bundle_sha256,
            "component_version": self.component_version,
            "source_revision": self.source_revision,
            "source_manifest_sha256": self.source_manifest_sha256,
            "signed_tuple_sha256": self.signed_tuple_sha256,
        }


@dataclass(frozen=True)
class EvidenceContext:
    scope: str
    customer_profile_id: str
    business_account_id: str
    phone_number_id: str
    identity_registry_sha256: str
    contract_sha256: str
    release_tuple_sha256: str
    component_bundle_sha256: str | None
    retention_days: int
    peer_uid: int
    gateway_socket: str | None


@dataclass(frozen=True)
class ValidatedEvidence:
    receipt_sha256: dict[str, str]
    source_artifact_sha256: dict[str, str]
    issued_at: dt.datetime
    expires_at: dt.datetime


@dataclass(frozen=True)
class Activation:
    scope: str
    customer_profile_id: str
    business_account_id: str
    phone_number_id: str
    identity_registry_sha256: str
    contract_sha256: str
    bridge_version: str
    retention_days: int
    peer_uid: int
    gateway_socket: str | None
    release: ReleaseBinding
    component_release: ComponentReleaseBinding | None
    issued_at: dt.datetime
    expires_at: dt.datetime
    receipt_sha256: str

    @property
    def production_enabled(self) -> bool:
        return self.scope == "production"


def canonical_json(value: Any) -> bytes:
    try:
        return json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ActivationError("WhatsApp activation data is not canonical JSON") from exc


def canonical_file(value: Any) -> bytes:
    return canonical_json(value) + b"\n"


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ActivationError(message)


def read_trusted_file(path: Path, *, label: str, maximum: int = MAX_TRUSTED_FILE_BYTES) -> bytes:
    candidate = Path(path).expanduser()
    if not candidate.is_absolute() or candidate.is_symlink():
        raise ActivationError(f"{label} path is unsafe")
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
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


def trusted_file_sha256(path: Path, *, label: str, maximum: int = MAX_TRUSTED_FILE_BYTES) -> str:
    return hashlib.sha256(read_trusted_file(path, label=label, maximum=maximum)).hexdigest()


def _timestamp(value: object, *, label: str) -> dt.datetime:
    if not isinstance(value, str):
        raise ActivationError(f"{label} is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ActivationError(f"{label} is invalid") from exc
    _require(parsed.tzinfo is not None and parsed.utcoffset() is not None, f"{label} lacks a timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    _require(value == normalized.isoformat().replace("+00:00", "Z"), f"{label} is not canonical UTC")
    return normalized


def _current_time(value: dt.datetime | None) -> dt.datetime:
    current = value or dt.datetime.now(dt.timezone.utc)
    _require(current.tzinfo is not None and current.utcoffset() is not None, "WhatsApp activation time lacks timezone")
    return current.astimezone(dt.timezone.utc).replace(microsecond=0)


def _sha256(value: object, *, label: str) -> str:
    if not isinstance(value, str) or SHA256.fullmatch(value) is None or value == "0" * 64:
        raise ActivationError(f"{label} is not a populated SHA-256 digest")
    return value


def _release(value: object) -> ReleaseBinding:
    _require(isinstance(value, dict) and set(value) == RELEASE_KEYS, "WhatsApp A1 release binding is invalid")
    version = value.get("version")
    revision = value.get("source_revision")
    _require(isinstance(version, str) and 1 <= len(version) <= 64, "WhatsApp A1 release version is invalid")
    _require(isinstance(revision, str) and REVISION.fullmatch(revision) is not None, "WhatsApp source revision is invalid")
    return ReleaseBinding(
        tuple_sha256=_sha256(value.get("tuple_sha256"), label="A1 release tuple SHA-256"),
        version=version,
        source_revision=revision,
        source_manifest_sha256=_sha256(
            value.get("source_manifest_sha256"), label="A1 release source manifest SHA-256"
        ),
    )


def release_binding_from_tuple(path: Path) -> ReleaseBinding:
    payload = read_trusted_file(path, label="A1 release tuple")
    try:
        value = strict_json_loads(payload)
    except StrictJSONError as exc:
        raise ActivationError(str(exc)) from exc
    _require(isinstance(value, dict) and payload == canonical_file(value), "A1 release tuple is not canonical JSON")
    body = value.get("body")
    _require(isinstance(body, dict), "A1 release tuple body is invalid")
    return _release(
        {
            "tuple_sha256": hashlib.sha256(payload).hexdigest(),
            "version": body.get("version"),
            "source_revision": body.get("source_revision"),
            "source_manifest_sha256": body.get("source_manifest_sha256"),
        }
    )


def component_release_binding(value: object) -> ComponentReleaseBinding:
    _require(
        isinstance(value, dict) and set(value) == COMPONENT_RELEASE_KEYS,
        "WhatsApp component release binding is invalid",
    )
    version = value.get("component_version")
    revision = value.get("source_revision")
    _require(isinstance(version, str) and 1 <= len(version) <= 64, "WhatsApp component version is invalid")
    _require(
        isinstance(revision, str) and REVISION.fullmatch(revision) is not None,
        "WhatsApp component source revision is invalid",
    )
    return ComponentReleaseBinding(
        bundle_sha256=_sha256(value.get("bundle_sha256"), label="WhatsApp component bundle SHA-256"),
        component_version=version,
        source_revision=revision,
        source_manifest_sha256=_sha256(
            value.get("source_manifest_sha256"), label="WhatsApp component source manifest SHA-256"
        ),
        signed_tuple_sha256=_sha256(
            value.get("signed_tuple_sha256"), label="WhatsApp component tuple SHA-256"
        ),
    )


def _gateway_socket(value: object, *, required: bool) -> str | None:
    if not required and value is None:
        return None
    _require(isinstance(value, str) and 1 <= len(value) <= 255, "WhatsApp gateway socket is invalid")
    path = PurePosixPath(value)
    _require(
        path.is_absolute()
        and value.startswith("/run/")
        and ".." not in path.parts
        and all(ord(character) >= 32 and ord(character) != 127 for character in value),
        "WhatsApp gateway socket is outside the production runtime boundary",
    )
    return value


def _owner_directory(path: Path) -> Path:
    candidate = Path(path).expanduser()
    _require(candidate.is_absolute(), "WhatsApp evidence directory must be absolute")
    try:
        metadata = os.lstat(candidate)
    except OSError as exc:
        raise ActivationError("WhatsApp evidence directory is unavailable") from exc
    _require(
        stat.S_ISDIR(metadata.st_mode)
        and not stat.S_ISLNK(metadata.st_mode)
        and metadata.st_uid in {0, os.geteuid()}
        and stat.S_IMODE(metadata.st_mode) == 0o700,
        "WhatsApp evidence directory must be owner-only mode 0700",
    )
    return candidate


def _read_owner_json(path: Path, *, label: str) -> tuple[dict[str, Any], bytes]:
    try:
        metadata = os.lstat(path)
    except OSError as exc:
        raise ActivationError(f"{label} is unavailable") from exc
    _require(
        stat.S_ISREG(metadata.st_mode)
        and not stat.S_ISLNK(metadata.st_mode)
        and metadata.st_uid in {0, os.geteuid()}
        and stat.S_IMODE(metadata.st_mode) == 0o600,
        f"{label} must be owner-only mode 0600",
    )
    try:
        payload = read_private_file(path, label=label, maximum_bytes=MAX_RECEIPT_BYTES)
        value = strict_json_loads(payload)
    except (RegistryError, StrictJSONError) as exc:
        raise ActivationError(str(exc)) from exc
    _require(isinstance(value, dict) and payload == canonical_file(value), f"{label} is not canonical JSON")
    return value, payload


def _evidence_layout(scope: str) -> dict[str, tuple[str, str]]:
    _require(scope in {"registration", "production"}, "WhatsApp activation scope is invalid")
    return PRODUCTION_EVIDENCE if scope == "production" else REGISTRATION_EVIDENCE


def validate_evidence_directory(
    path: Path,
    *,
    context: EvidenceContext,
    now: dt.datetime | None = None,
) -> ValidatedEvidence:
    candidate = _owner_directory(path)
    layout = _evidence_layout(context.scope)
    observed = {entry.name for entry in candidate.iterdir()}
    _require(
        observed == {filename for filename, _status in layout.values()},
        "WhatsApp evidence directory contains missing or unsupported files",
    )
    current = _current_time(now)
    receipt_hashes: dict[str, str] = {}
    source_hashes: dict[str, str] = {}
    issued_timestamps: list[dt.datetime] = []
    expiries: list[dt.datetime] = []
    for gate, (filename, expected_status) in layout.items():
        value, payload = _read_owner_json(candidate / filename, label=f"WhatsApp {gate} evidence")
        _require(set(value) == GATE_KEYS, f"WhatsApp {gate} evidence fields drifted")
        issued_at = _timestamp(value.get("issued_at"), label=f"WhatsApp {gate} issued_at")
        expires_at = _timestamp(value.get("expires_at"), label=f"WhatsApp {gate} expires_at")
        _require(
            value.get("schema_version") == 1
            and value.get("gate") == gate
            and value.get("status") == expected_status
            and value.get("scope") == context.scope
            and value.get("product") == PRODUCT
            and value.get("customer_profile_id") == context.customer_profile_id
            and value.get("business_account_id") == context.business_account_id
            and value.get("phone_number_id") == context.phone_number_id
            and value.get("identity_registry_sha256") == context.identity_registry_sha256
            and value.get("contract_sha256") == context.contract_sha256
            and value.get("release_tuple_sha256") == context.release_tuple_sha256
            and value.get("component_bundle_sha256") == context.component_bundle_sha256
            and value.get("retention_days") == context.retention_days
            and value.get("peer_uid") == context.peer_uid
            and value.get("gateway_socket") == context.gateway_socket
            and value.get("approved") is True
            and value.get("value_free") is True
            and issued_at <= current <= expires_at
            and issued_at < expires_at
            and expires_at - issued_at <= MAX_VALIDITY,
            f"WhatsApp {gate} evidence is stale, unapproved, or bound to another deployment",
        )
        for field in ("identity_registry_sha256", "contract_sha256", "release_tuple_sha256"):
            _sha256(value.get(field), label=f"WhatsApp {gate} {field}")
        if context.component_bundle_sha256 is not None:
            _sha256(value.get("component_bundle_sha256"), label=f"WhatsApp {gate} component bundle SHA-256")
        source_hashes[gate] = _sha256(
            value.get("source_artifact_sha256"), label=f"WhatsApp {gate} source artifact SHA-256"
        )
        receipt_hashes[gate] = hashlib.sha256(payload).hexdigest()
        issued_timestamps.append(issued_at)
        expiries.append(expires_at)
    _require(
        len(set(source_hashes.values())) == len(source_hashes),
        "WhatsApp evidence gates must bind distinct source artifacts",
    )
    return ValidatedEvidence(
        receipt_sha256=dict(sorted(receipt_hashes.items())),
        source_artifact_sha256=dict(sorted(source_hashes.items())),
        issued_at=max(issued_timestamps),
        expires_at=min(expiries),
    )


def _load_public_key(path: Path) -> tuple[Ed25519PublicKey, str]:
    payload = read_trusted_file(path, label="WhatsApp activation public key")
    try:
        key = serialization.load_pem_public_key(payload)
    except (TypeError, ValueError) as exc:
        raise ActivationError("WhatsApp activation public key is invalid") from exc
    _require(isinstance(key, Ed25519PublicKey), "WhatsApp activation public key is not Ed25519")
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
    customer_profile_id: str,
    release: ReleaseBinding,
    evidence_dir: Path,
    expected_peer_uid: int,
    gateway_socket: str | None,
    component_bundle_sha256: str | None = None,
    expected_component_release: ComponentReleaseBinding | None = None,
    now: dt.datetime | None = None,
) -> Activation:
    _require(required_scope in {"registration", "production"}, "required WhatsApp activation scope is invalid")
    value, payload = _read_owner_json(Path(receipt_path), label="WhatsApp activation receipt")
    _require(set(value) == ROOT_KEYS, "WhatsApp activation receipt fields drifted")
    body = value.get("body")
    _require(isinstance(body, dict) and set(body) == BODY_KEYS, "WhatsApp activation body fields drifted")

    key, public_key_sha256 = _load_public_key(Path(public_key_path))
    _require(value.get("public_key_sha256") == public_key_sha256, "WhatsApp activation public-key identity differs")
    _require(value.get("signature_algorithm") == "Ed25519", "WhatsApp activation signature algorithm is invalid")
    signature_text = value.get("signature_base64")
    _require(isinstance(signature_text, str), "WhatsApp activation signature is missing")
    try:
        signature = base64.b64decode(signature_text, validate=True)
        key.verify(signature, canonical_json(body))
    except (ValueError, InvalidSignature) as exc:
        raise ActivationError("WhatsApp activation signature is invalid") from exc

    scope = body.get("scope")
    expected_status = "APPROVED_WHATSAPP_PRODUCTION" if scope == "production" else "APPROVED_WHATSAPP_REGISTRATION_ONLY"
    _require(
        body.get("schema_version") == 2
        and body.get("product") == PRODUCT
        and scope in {"registration", "production"}
        and body.get("status") == expected_status
        and body.get("production_enabled") is (scope == "production"),
        "WhatsApp activation status or scope is invalid",
    )
    if required_scope == "production":
        _require(scope == "production", "WhatsApp production activation is not approved")
    else:
        _require(scope == "registration", "WhatsApp registration requires a registration-only receipt")

    _require(SAFE_PROFILE.fullmatch(customer_profile_id) is not None, "WhatsApp customer profile is invalid")
    _require(
        body.get("customer_profile_id") == customer_profile_id
        and body.get("business_account_id") == registry.business_account_id
        and body.get("phone_number_id") == registry.phone_number_id
        and body.get("identity_registry_sha256") == registry.sha256
        and body.get("contract_sha256") == contract_sha256
        and body.get("bridge_version") == bridge_version
        and body.get("retention_days") == registry.retention_days
        and body.get("peer_uid") == expected_peer_uid,
        "WhatsApp activation is bound to another customer, identity registry, contract, or runtime",
    )
    _sha256(body.get("identity_registry_sha256"), label="identity_registry_sha256")
    _sha256(body.get("contract_sha256"), label="contract_sha256")
    _require(
        isinstance(expected_peer_uid, int) and not isinstance(expected_peer_uid, bool) and expected_peer_uid > 0,
        "WhatsApp reverse-proxy peer UID is invalid",
    )
    body_release = _release(body.get("release"))
    _require(body_release == release, "WhatsApp activation is bound to another A1 release")

    expected_gateway = _gateway_socket(gateway_socket, required=scope == "production")
    _require(
        _gateway_socket(body.get("gateway_socket"), required=scope == "production") == expected_gateway,
        "WhatsApp activation is bound to another gateway socket",
    )
    component_value = body.get("component_release")
    if scope == "production":
        body_component = component_release_binding(component_value)
        _require(
            component_bundle_sha256 == body_component.bundle_sha256,
            "WhatsApp activation is bound to another component bundle",
        )
        if expected_component_release is not None:
            _require(
                body_component == expected_component_release,
                "WhatsApp activation is bound to another signed component release",
            )
    else:
        _require(
            component_value is None and component_bundle_sha256 is None and expected_component_release is None,
            "WhatsApp registration receipt cannot bind a production component release",
        )
        body_component = None

    issued_at = _timestamp(body.get("issued_at"), label="issued_at")
    expires_at = _timestamp(body.get("expires_at"), label="expires_at")
    current = _current_time(now)
    _require(
        issued_at <= current <= expires_at
        and issued_at < expires_at
        and expires_at - issued_at <= MAX_VALIDITY,
        "WhatsApp activation receipt is expired or has an invalid validity window",
    )
    context = EvidenceContext(
        scope=scope,
        customer_profile_id=customer_profile_id,
        business_account_id=registry.business_account_id,
        phone_number_id=registry.phone_number_id,
        identity_registry_sha256=registry.sha256,
        contract_sha256=contract_sha256,
        release_tuple_sha256=release.tuple_sha256,
        component_bundle_sha256=body_component.bundle_sha256 if body_component else None,
        retention_days=registry.retention_days,
        peer_uid=expected_peer_uid,
        gateway_socket=expected_gateway,
    )
    evidence = validate_evidence_directory(evidence_dir, context=context, now=current)
    _require(
        body.get("evidence") == evidence.receipt_sha256
        and evidence.issued_at <= issued_at
        and expires_at <= evidence.expires_at,
        "WhatsApp activation evidence binding differs or expires first",
    )
    return Activation(
        scope=scope,
        customer_profile_id=customer_profile_id,
        business_account_id=registry.business_account_id,
        phone_number_id=registry.phone_number_id,
        identity_registry_sha256=registry.sha256,
        contract_sha256=contract_sha256,
        bridge_version=bridge_version,
        retention_days=registry.retention_days,
        peer_uid=expected_peer_uid,
        gateway_socket=expected_gateway,
        release=body_release,
        component_release=body_component,
        issued_at=issued_at,
        expires_at=expires_at,
        receipt_sha256=hashlib.sha256(payload).hexdigest(),
    )


def _private_key(path: Path) -> Ed25519PrivateKey:
    try:
        payload = read_private_file(path, label="WhatsApp activation private key", maximum_bytes=128 * 1024)
        key = serialization.load_pem_private_key(payload, password=None)
    except (RegistryError, TypeError, ValueError) as exc:
        raise ActivationError("WhatsApp activation private key is invalid or unavailable") from exc
    _require(isinstance(key, Ed25519PrivateKey), "WhatsApp activation private key is not Ed25519")
    return key


def _write_new_owner_file(path: Path, payload: bytes, *, mode: int = 0o600) -> Path:
    candidate = Path(path).expanduser()
    _require(
        candidate.is_absolute() and not candidate.exists() and not candidate.is_symlink(),
        "WhatsApp activation output must be a new absolute path",
    )
    _owner_directory(candidate.parent)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(candidate, flags, mode)
        with os.fdopen(descriptor, "wb") as stream:
            os.fchmod(stream.fileno(), mode)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        directory = os.open(candidate.parent, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0))
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except OSError as exc:
        with contextlib.suppress(OSError):
            candidate.unlink(missing_ok=True)
        raise ActivationError("WhatsApp activation output could not be written") from exc
    return candidate


def generate_keypair(private_path: Path, public_path: Path) -> tuple[Path, Path]:
    private = Path(private_path).expanduser()
    public = Path(public_path).expanduser()
    _require(private.parent == public.parent, "WhatsApp activation keypair must share one owner-only directory")
    key = Ed25519PrivateKey.generate()
    private_payload = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public_payload = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return (
        _write_new_owner_file(private, private_payload),
        _write_new_owner_file(public, public_payload),
    )


def issue_activation(
    *,
    output: Path,
    private_key_path: Path,
    public_key_path: Path,
    scope: str,
    registry: IdentityRegistry,
    contract_sha256: str,
    bridge_version: str,
    customer_profile_id: str,
    peer_uid: int,
    gateway_socket: str | None,
    release: ReleaseBinding,
    component_release: ComponentReleaseBinding | None,
    evidence_dir: Path,
    issued_at: dt.datetime,
    expires_at: dt.datetime,
) -> Path:
    _require(scope in {"registration", "production"}, "WhatsApp activation scope is invalid")
    current = _current_time(issued_at)
    expiry = _current_time(expires_at)
    _require(current < expiry and expiry - current <= MAX_VALIDITY, "WhatsApp activation validity window is invalid")
    _require(
        abs(_current_time(None) - current) <= MAX_CLOCK_SKEW,
        "WhatsApp activation issued_at differs from the current clock",
    )
    _require(SAFE_PROFILE.fullmatch(customer_profile_id) is not None, "WhatsApp customer profile is invalid")
    _require(isinstance(bridge_version, str) and 1 <= len(bridge_version) <= 64, "WhatsApp bridge version is invalid")
    _sha256(contract_sha256, label="contract SHA-256")
    _release(release.as_dict())
    _require(
        isinstance(peer_uid, int) and not isinstance(peer_uid, bool) and peer_uid > 0,
        "WhatsApp reverse-proxy peer UID is invalid",
    )
    gateway = _gateway_socket(gateway_socket, required=scope == "production")
    if scope == "production":
        _require(component_release is not None, "WhatsApp production requires a signed component release")
        component_release_binding(component_release.as_dict())
    else:
        _require(component_release is None, "WhatsApp registration cannot bind a production component release")

    context = EvidenceContext(
        scope=scope,
        customer_profile_id=customer_profile_id,
        business_account_id=registry.business_account_id,
        phone_number_id=registry.phone_number_id,
        identity_registry_sha256=registry.sha256,
        contract_sha256=contract_sha256,
        release_tuple_sha256=release.tuple_sha256,
        component_bundle_sha256=component_release.bundle_sha256 if component_release else None,
        retention_days=registry.retention_days,
        peer_uid=peer_uid,
        gateway_socket=gateway,
    )
    evidence = validate_evidence_directory(evidence_dir, context=context, now=current)
    _require(expiry <= evidence.expires_at, "WhatsApp activation cannot outlive its evidence")

    private_key = _private_key(private_key_path)
    public_key, public_sha256 = _load_public_key(public_key_path)
    supplied = public_key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    derived = private_key.public_key().public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    _require(supplied == derived, "WhatsApp activation private and public keys do not match")
    body = {
        "schema_version": 2,
        "status": "APPROVED_WHATSAPP_PRODUCTION"
        if scope == "production"
        else "APPROVED_WHATSAPP_REGISTRATION_ONLY",
        "scope": scope,
        "product": PRODUCT,
        "production_enabled": scope == "production",
        "customer_profile_id": customer_profile_id,
        "business_account_id": registry.business_account_id,
        "phone_number_id": registry.phone_number_id,
        "identity_registry_sha256": registry.sha256,
        "contract_sha256": contract_sha256,
        "bridge_version": bridge_version,
        "retention_days": registry.retention_days,
        "peer_uid": peer_uid,
        "gateway_socket": gateway,
        "release": release.as_dict(),
        "component_release": component_release.as_dict() if component_release else None,
        "issued_at": current.isoformat().replace("+00:00", "Z"),
        "expires_at": expiry.isoformat().replace("+00:00", "Z"),
        "evidence": evidence.receipt_sha256,
    }
    receipt = {
        "body": body,
        "public_key_sha256": public_sha256,
        "signature_algorithm": "Ed25519",
        "signature_base64": base64.b64encode(private_key.sign(canonical_json(body))).decode("ascii"),
    }
    return _write_new_owner_file(output, canonical_file(receipt))
