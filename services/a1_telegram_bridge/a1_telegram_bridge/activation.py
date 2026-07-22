"""Signed, customer-bound production activation for the Telegram bridge."""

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

from .registry import Identity
from .secure_state import SecureStateError, read_owner_file, strict_json_loads
from .transport import (
    API_ROOT,
    MAX_API_RESPONSE_BYTES,
    MAX_INPUT_MESSAGE_CHARS,
    MAX_MESSAGE_CHARS,
    MAX_OUTBOUND_AUDIO_BYTES,
    MAX_UPDATES,
    MAX_VOICE_BYTES,
    METHODS,
    POLL_TIMEOUT,
    TOKEN_RE,
)

PRODUCT = "A1 Suite, built on Odoo Community 19"
MAX_JSON_BYTES = 512 * 1024
MAX_VALIDITY = dt.timedelta(days=31)
MAX_CLOCK_SKEW = dt.timedelta(minutes=5)
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
SAFE_PROFILE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{1,127}\Z")
ROOT_KEYS = frozenset({"body", "public_key_sha256", "signature_algorithm", "signature_base64"})
BODY_KEYS = frozenset(
    {
        "schema_version",
        "status",
        "product",
        "customer_profile_id",
        "bot_id",
        "identity_registry_sha256",
        "contract_sha256",
        "bridge_version",
        "audit_retention_days",
        "gateway_socket",
        "features",
        "release",
        "evidence",
        "issued_at",
        "expires_at",
        "production_enabled",
    }
)
FEATURE_KEYS = frozenset({"reporting", "tasks", "voice"})
RELEASE_KEYS = frozenset({"tuple_sha256", "version", "source_revision", "source_manifest_sha256"})
GATE_KEYS = frozenset(
    {
        "schema_version",
        "gate",
        "status",
        "product",
        "customer_profile_id",
        "bot_id",
        "identity_registry_sha256",
        "contract_sha256",
        "release_tuple_sha256",
        "features_sha256",
        "audit_retention_days",
        "source_artifact_sha256",
        "issued_at",
        "expires_at",
        "approved",
        "value_free",
    }
)
COMMON_EVIDENCE: dict[str, tuple[str, str]] = {
    "bot_registration": ("bot-registration.json", "PASS_TELEGRAM_BOT_REGISTRATION"),
    "sender_allowlist_review": ("sender-allowlist-review.json", "PASS_TELEGRAM_SENDER_ALLOWLIST_REVIEW"),
    "privacy_retention_review": ("privacy-retention-review.json", "PASS_TELEGRAM_PRIVACY_RETENTION_REVIEW"),
    "native_linux_runtime": ("native-linux-runtime.json", "PASS_TELEGRAM_NATIVE_LINUX_RUNTIME"),
    "egress_policy": ("egress-policy.json", "PASS_TELEGRAM_BOUNDED_EGRESS"),
    "sidecar_certification": ("sidecar-certification.json", "PASS_TELEGRAM_SIDECAR_CERTIFICATION"),
    "secret_store": ("secret-store.json", "PASS_TELEGRAM_SECRET_STORE"),
    "rollback_test": ("rollback-test.json", "PASS_TELEGRAM_ROLLBACK"),
    "owner_activation": ("owner-activation.json", "APPROVE_TELEGRAM_PRODUCTION"),
}
VOICE_EVIDENCE: dict[str, tuple[str, str]] = {
    "model_voice_tuple": ("model-voice-tuple.json", "PASS_TELEGRAM_MODEL_VOICE_TUPLE"),
    "voice_consent_review": ("voice-consent-review.json", "PASS_TELEGRAM_VOICE_CONSENT_REVIEW"),
}


class ActivationError(ValueError):
    """Telegram activation evidence is absent, stale, ambiguous, or invalid."""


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
class EvidenceContext:
    customer_profile_id: str
    bot_id: int
    identity_registry_sha256: str
    contract_sha256: str
    release_tuple_sha256: str
    features_sha256: str
    audit_retention_days: int


@dataclass(frozen=True)
class ValidatedEvidence:
    receipt_sha256: dict[str, str]
    source_artifact_sha256: dict[str, str]
    issued_at: dt.datetime
    expires_at: dt.datetime


@dataclass(frozen=True)
class Activation:
    customer_profile_id: str
    bot_id: int
    identity_registry_sha256: str
    contract_sha256: str
    bridge_version: str
    audit_retention_days: int
    gateway_socket: str
    features: dict[str, bool]
    release: ReleaseBinding
    issued_at: dt.datetime
    expires_at: dt.datetime
    receipt_sha256: str

    @property
    def production_enabled(self) -> bool:
        return True


def canonical_json(value: Any) -> bytes:
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ActivationError("Telegram activation data is not canonical JSON") from exc


def canonical_file(value: Any) -> bytes:
    return canonical_json(value) + b"\n"


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ActivationError(message)


def _sha256(value: object, *, label: str) -> str:
    _require(
        isinstance(value, str) and SHA256_RE.fullmatch(value) is not None and value != "0" * 64,
        f"{label} is not a populated SHA-256 digest",
    )
    return value


def _timestamp(value: object, *, label: str) -> dt.datetime:
    _require(isinstance(value, str), f"{label} is invalid")
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ActivationError(f"{label} is invalid") from exc
    _require(parsed.tzinfo is not None and parsed.utcoffset() is not None, f"{label} lacks a timezone")
    normalized = parsed.astimezone(dt.timezone.utc).replace(microsecond=0)
    _require(
        value == normalized.isoformat().replace("+00:00", "Z"),
        f"{label} is not canonical UTC",
    )
    return normalized


def _current_time(value: dt.datetime | None) -> dt.datetime:
    current = value or dt.datetime.now(dt.timezone.utc)
    _require(current.tzinfo is not None and current.utcoffset() is not None, "Telegram activation time lacks a timezone")
    return current.astimezone(dt.timezone.utc).replace(microsecond=0)


def _read_json(path: Path, *, label: str, owner_only: bool) -> tuple[dict[str, Any], bytes]:
    modes = frozenset({0o600}) if owner_only else frozenset({0o600, 0o644})
    try:
        payload = read_owner_file(path, label=label, maximum=MAX_JSON_BYTES, allowed_modes=modes)
        value = strict_json_loads(payload, label=label)
    except SecureStateError as exc:
        raise ActivationError(str(exc)) from exc
    _require(isinstance(value, dict), f"{label} must be a JSON object")
    _require(payload == canonical_file(value), f"{label} is not canonical JSON")
    return value, payload


def trusted_file_sha256(path: Path, *, label: str, owner_only: bool = False) -> str:
    modes = frozenset({0o600}) if owner_only else frozenset({0o600, 0o644})
    try:
        payload = read_owner_file(path, label=label, maximum=MAX_JSON_BYTES, allowed_modes=modes)
    except SecureStateError as exc:
        raise ActivationError(str(exc)) from exc
    return hashlib.sha256(payload).hexdigest()


def registry_sha256(path: Path) -> str:
    try:
        payload = read_owner_file(path, label="Telegram identity registry", maximum=1024 * 1024)
    except SecureStateError as exc:
        raise ActivationError(str(exc)) from exc
    return hashlib.sha256(payload).hexdigest()


def token_bot_id(token: str) -> int:
    _require(isinstance(token, str) and TOKEN_RE.fullmatch(token) is not None, "Telegram bot token is malformed")
    return int(token.partition(":")[0])


def features_for_registry(registry: dict[int, Identity], *, voice_enabled: bool) -> dict[str, bool]:
    _require(isinstance(voice_enabled, bool), "Telegram voice feature flag is invalid")
    return {
        "reporting": any("reporting" in identity.roles for identity in registry.values()),
        "tasks": any("tasks" in identity.roles for identity in registry.values()),
        "voice": voice_enabled,
    }


def features_sha256(features: dict[str, bool]) -> str:
    _validate_features(features)
    return hashlib.sha256(canonical_json(features)).hexdigest()


def _validate_features(value: object) -> dict[str, bool]:
    _require(
        isinstance(value, dict)
        and set(value) == FEATURE_KEYS
        and all(isinstance(item, bool) for item in value.values()),
        "Telegram activation feature binding is invalid",
    )
    return value


def _gateway_socket(value: object) -> str:
    _require(isinstance(value, str) and 1 <= len(value) <= 255, "Telegram gateway socket is invalid")
    path = PurePosixPath(value)
    _require(
        path.is_absolute()
        and value.startswith("/run/")
        and ".." not in path.parts
        and all(ord(character) >= 32 and ord(character) != 127 for character in value),
        "Telegram gateway socket is outside the production runtime boundary",
    )
    return value


def _release(value: object) -> ReleaseBinding:
    _require(isinstance(value, dict) and set(value) == RELEASE_KEYS, "Telegram release binding is invalid")
    version = value.get("version")
    revision = value.get("source_revision")
    _require(isinstance(version, str) and 1 <= len(version) <= 64, "Telegram release version is invalid")
    _require(isinstance(revision, str) and re.fullmatch(r"[0-9a-f]{40}", revision) is not None, "Telegram source revision is invalid")
    return ReleaseBinding(
        tuple_sha256=_sha256(value.get("tuple_sha256"), label="release tuple SHA-256"),
        version=version,
        source_revision=revision,
        source_manifest_sha256=_sha256(
            value.get("source_manifest_sha256"), label="release source manifest SHA-256"
        ),
    )


def release_binding_from_tuple(path: Path) -> ReleaseBinding:
    value, payload = _read_json(path, label="A1 release tuple", owner_only=False)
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


def validate_contract(path: Path, *, bridge_version: str) -> str:
    value, payload = _read_json(path, label="Telegram bridge contract", owner_only=False)
    expected_top = {
        "schema_version",
        "contract_id",
        "product",
        "component",
        "component_version",
        "provider",
        "identity",
        "runtime",
        "limits",
    }
    _require(set(value) == expected_top, "Telegram bridge contract fields drifted")
    provider = value.get("provider")
    identity = value.get("identity")
    runtime = value.get("runtime")
    limits = value.get("limits")
    _require(
        value.get("schema_version") == 1
        and value.get("contract_id") == "A1-TELEGRAM-BRIDGE-2026-07-22"
        and value.get("product") == PRODUCT
        and value.get("component") == "a1_telegram_bridge"
        and value.get("component_version") == bridge_version,
        "Telegram bridge contract identity differs",
    )
    _require(
        provider
        == {
            "api_origin": API_ROOT,
            "mode": "outbound_long_polling",
            "methods": sorted(METHODS),
            "inbound_listener": False,
        },
        "Telegram provider contract differs from the transport",
    )
    _require(
        identity
        == {
            "accepted_chat_types": ["private"],
            "registry_binding": "exact_file_sha256",
            "unregistered_action": "flat_refusal_without_capability_disclosure",
        },
        "Telegram identity contract differs",
    )
    _require(
        runtime
        == {
            "audit_key_source": "owner_only_file",
            "bot_token_source": "owner_only_file",
            "copilot_transport": "unix_socket",
            "state_directory_mode": "0700",
            "state_file_mode": "0600",
        },
        "Telegram runtime contract differs",
    )
    _require(
        limits
        == {
            "audit_retention_days_max": 365,
            "audit_retention_days_min": 1,
            "input_message_chars": MAX_INPUT_MESSAGE_CHARS,
            "outbound_audio_bytes": MAX_OUTBOUND_AUDIO_BYTES,
            "output_message_chars": MAX_MESSAGE_CHARS,
            "poll_timeout_seconds": POLL_TIMEOUT,
            "response_bytes": MAX_API_RESPONSE_BYTES,
            "updates_per_poll": MAX_UPDATES,
            "voice_bytes": MAX_VOICE_BYTES,
        },
        "Telegram bounded transport contract differs",
    )
    return hashlib.sha256(payload).hexdigest()


def _evidence_layout(*, voice_enabled: bool) -> dict[str, tuple[str, str]]:
    return {**COMMON_EVIDENCE, **(VOICE_EVIDENCE if voice_enabled else {})}


def _owner_directory(path: Path) -> Path:
    candidate = Path(path).expanduser()
    _require(candidate.is_absolute(), "Telegram evidence directory must be absolute")
    try:
        metadata = os.lstat(candidate)
    except OSError as exc:
        raise ActivationError("Telegram evidence directory is unavailable") from exc
    _require(
        stat.S_ISDIR(metadata.st_mode)
        and not stat.S_ISLNK(metadata.st_mode)
        and metadata.st_uid in {0, os.geteuid()}
        and stat.S_IMODE(metadata.st_mode) == 0o700,
        "Telegram evidence directory must be owner-only mode 0700",
    )
    return candidate


def validate_evidence_directory(
    path: Path,
    *,
    context: EvidenceContext,
    voice_enabled: bool,
    now: dt.datetime | None = None,
) -> ValidatedEvidence:
    candidate = _owner_directory(path)
    layout = _evidence_layout(voice_enabled=voice_enabled)
    observed = {entry.name for entry in candidate.iterdir()}
    _require(
        observed == {filename for filename, _status in layout.values()},
        "Telegram evidence directory contains missing or unsupported files",
    )
    current = _current_time(now)
    receipt_hashes: dict[str, str] = {}
    source_hashes: dict[str, str] = {}
    issued_timestamps: list[dt.datetime] = []
    expiries: list[dt.datetime] = []
    for gate, (filename, status) in layout.items():
        value, payload = _read_json(candidate / filename, label=f"Telegram {gate} evidence", owner_only=True)
        _require(set(value) == GATE_KEYS, f"Telegram {gate} evidence fields drifted")
        issued_at = _timestamp(value.get("issued_at"), label=f"Telegram {gate} issued_at")
        expires_at = _timestamp(value.get("expires_at"), label=f"Telegram {gate} expires_at")
        _require(
            value.get("schema_version") == 1
            and value.get("gate") == gate
            and value.get("status") == status
            and value.get("product") == PRODUCT
            and value.get("customer_profile_id") == context.customer_profile_id
            and value.get("bot_id") == context.bot_id
            and value.get("identity_registry_sha256") == context.identity_registry_sha256
            and value.get("contract_sha256") == context.contract_sha256
            and value.get("release_tuple_sha256") == context.release_tuple_sha256
            and value.get("features_sha256") == context.features_sha256
            and value.get("audit_retention_days") == context.audit_retention_days
            and value.get("approved") is True
            and value.get("value_free") is True
            and issued_at <= current <= expires_at
            and issued_at < expires_at
            and expires_at - issued_at <= MAX_VALIDITY,
            f"Telegram {gate} evidence is stale, unapproved, or bound to another deployment",
        )
        for field in (
            "identity_registry_sha256",
            "contract_sha256",
            "release_tuple_sha256",
            "features_sha256",
        ):
            _sha256(value.get(field), label=f"Telegram {gate} {field}")
        source_hashes[gate] = _sha256(
            value.get("source_artifact_sha256"), label=f"Telegram {gate} source artifact SHA-256"
        )
        receipt_hashes[gate] = hashlib.sha256(payload).hexdigest()
        issued_timestamps.append(issued_at)
        expiries.append(expires_at)
    _require(
        len(set(source_hashes.values())) == len(source_hashes),
        "Telegram evidence gates must bind distinct source artifacts",
    )
    return ValidatedEvidence(
        receipt_sha256=dict(sorted(receipt_hashes.items())),
        source_artifact_sha256=dict(sorted(source_hashes.items())),
        issued_at=max(issued_timestamps),
        expires_at=min(expiries),
    )


def _load_public_key(path: Path) -> tuple[Ed25519PublicKey, str]:
    try:
        payload = read_owner_file(
            path,
            label="Telegram activation public key",
            maximum=128 * 1024,
            allowed_modes=frozenset({0o600, 0o644}),
        )
    except SecureStateError as exc:
        raise ActivationError(str(exc)) from exc
    try:
        key = serialization.load_pem_public_key(payload)
    except (TypeError, ValueError) as exc:
        raise ActivationError("Telegram activation public key is invalid") from exc
    _require(isinstance(key, Ed25519PublicKey), "Telegram activation public key is not Ed25519")
    der = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return key, hashlib.sha256(der).hexdigest()


def load_activation(
    receipt_path: Path,
    public_key_path: Path,
    *,
    customer_profile_id: str,
    bot_id: int,
    identity_registry_sha256: str,
    contract_sha256: str,
    bridge_version: str,
    audit_retention_days: int,
    gateway_socket: str,
    features: dict[str, bool],
    release: ReleaseBinding,
    evidence_dir: Path,
    now: dt.datetime | None = None,
) -> Activation:
    value, payload = _read_json(receipt_path, label="Telegram activation receipt", owner_only=True)
    _require(set(value) == ROOT_KEYS, "Telegram activation receipt fields drifted")
    body = value.get("body")
    _require(isinstance(body, dict) and set(body) == BODY_KEYS, "Telegram activation body fields drifted")
    key, public_key_sha256 = _load_public_key(public_key_path)
    _require(value.get("public_key_sha256") == public_key_sha256, "Telegram activation public-key identity differs")
    _require(value.get("signature_algorithm") == "Ed25519", "Telegram activation signature algorithm is invalid")
    signature_text = value.get("signature_base64")
    _require(isinstance(signature_text, str), "Telegram activation signature is missing")
    try:
        signature = base64.b64decode(signature_text, validate=True)
        key.verify(signature, canonical_json(body))
    except (ValueError, InvalidSignature) as exc:
        raise ActivationError("Telegram activation signature is invalid") from exc

    _require(SAFE_PROFILE_RE.fullmatch(customer_profile_id) is not None, "Telegram customer profile is invalid")
    _require(isinstance(bot_id, int) and not isinstance(bot_id, bool) and bot_id > 0, "Telegram bot ID is invalid")
    _sha256(identity_registry_sha256, label="identity registry SHA-256")
    _sha256(contract_sha256, label="contract SHA-256")
    expected_features = _validate_features(features)
    _gateway_socket(gateway_socket)
    _require(
        isinstance(audit_retention_days, int)
        and not isinstance(audit_retention_days, bool)
        and 1 <= audit_retention_days <= 365,
        "Telegram audit retention is invalid",
    )
    body_release = _release(body.get("release"))
    body_features = _validate_features(body.get("features"))
    _require(
        body.get("schema_version") == 1
        and body.get("status") == "APPROVED_TELEGRAM_PRODUCTION"
        and body.get("product") == PRODUCT
        and body.get("production_enabled") is True
        and body.get("customer_profile_id") == customer_profile_id
        and body.get("bot_id") == bot_id
        and body.get("identity_registry_sha256") == identity_registry_sha256
        and body.get("contract_sha256") == contract_sha256
        and body.get("bridge_version") == bridge_version
        and body.get("audit_retention_days") == audit_retention_days
        and body.get("gateway_socket") == gateway_socket
        and body_features == expected_features
        and body_release == release,
        "Telegram activation is bound to another customer, bot, registry, release, or runtime",
    )
    issued_at = _timestamp(body.get("issued_at"), label="Telegram activation issued_at")
    expires_at = _timestamp(body.get("expires_at"), label="Telegram activation expires_at")
    current = _current_time(now)
    _require(
        issued_at <= current <= expires_at
        and issued_at < expires_at
        and expires_at - issued_at <= MAX_VALIDITY,
        "Telegram activation is expired or has an invalid validity window",
    )
    context = EvidenceContext(
        customer_profile_id=customer_profile_id,
        bot_id=bot_id,
        identity_registry_sha256=identity_registry_sha256,
        contract_sha256=contract_sha256,
        release_tuple_sha256=release.tuple_sha256,
        features_sha256=features_sha256(expected_features),
        audit_retention_days=audit_retention_days,
    )
    evidence = validate_evidence_directory(
        evidence_dir,
        context=context,
        voice_enabled=expected_features["voice"],
        now=current,
    )
    _require(
        body.get("evidence") == evidence.receipt_sha256
        and evidence.issued_at <= issued_at
        and expires_at <= evidence.expires_at,
        "Telegram activation evidence binding differs or expires first",
    )
    return Activation(
        customer_profile_id=customer_profile_id,
        bot_id=bot_id,
        identity_registry_sha256=identity_registry_sha256,
        contract_sha256=contract_sha256,
        bridge_version=bridge_version,
        audit_retention_days=audit_retention_days,
        gateway_socket=gateway_socket,
        features=dict(body_features),
        release=body_release,
        issued_at=issued_at,
        expires_at=expires_at,
        receipt_sha256=hashlib.sha256(payload).hexdigest(),
    )


def generate_keypair(private_path: Path, public_path: Path) -> tuple[Path, Path]:
    private = Path(private_path).expanduser()
    public = Path(public_path).expanduser()
    _require(private.is_absolute() and public.is_absolute(), "Telegram activation key paths must be absolute")
    _require(not private.exists() and not private.is_symlink(), "Telegram activation private key already exists")
    _require(not public.exists() and not public.is_symlink(), "Telegram activation public key already exists")
    parent = _owner_directory(private.parent)
    _require(public.parent == parent, "Telegram activation keypair must share one owner-only directory")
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
    _write_new(private, private_payload, mode=0o600)
    _write_new(public, public_payload, mode=0o600)
    return private, public


def _private_key(path: Path) -> Ed25519PrivateKey:
    try:
        payload = read_owner_file(path, label="Telegram activation private key", maximum=128 * 1024)
        key = serialization.load_pem_private_key(payload, password=None)
    except (SecureStateError, TypeError, ValueError) as exc:
        raise ActivationError("Telegram activation private key is invalid or unavailable") from exc
    _require(isinstance(key, Ed25519PrivateKey), "Telegram activation private key is not Ed25519")
    return key


def _write_new(path: Path, payload: bytes, *, mode: int) -> Path:
    candidate = Path(path).expanduser()
    _require(candidate.is_absolute() and not candidate.exists() and not candidate.is_symlink(), "Telegram activation output must be a new absolute path")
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
        raise ActivationError("Telegram activation output could not be written") from exc
    return candidate


def issue_activation(
    *,
    output: Path,
    private_key_path: Path,
    public_key_path: Path,
    customer_profile_id: str,
    bot_id: int,
    identity_registry_sha256: str,
    contract_sha256: str,
    bridge_version: str,
    audit_retention_days: int,
    gateway_socket: str,
    features: dict[str, bool],
    release: ReleaseBinding,
    evidence_dir: Path,
    issued_at: dt.datetime,
    expires_at: dt.datetime,
) -> Path:
    _require(issued_at.tzinfo is not None and issued_at.utcoffset() is not None, "Telegram activation issued_at lacks a timezone")
    _require(expires_at.tzinfo is not None and expires_at.utcoffset() is not None, "Telegram activation expires_at lacks a timezone")
    current = issued_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    expiry = expires_at.astimezone(dt.timezone.utc).replace(microsecond=0)
    _require(current < expiry and expiry - current <= MAX_VALIDITY, "Telegram activation validity window is invalid")
    _require(
        abs(_current_time(None) - current) <= MAX_CLOCK_SKEW,
        "Telegram activation issued_at differs from the current clock",
    )
    _require(SAFE_PROFILE_RE.fullmatch(customer_profile_id) is not None, "Telegram customer profile is invalid")
    _require(isinstance(bot_id, int) and not isinstance(bot_id, bool) and bot_id > 0, "Telegram bot ID is invalid")
    _sha256(identity_registry_sha256, label="identity registry SHA-256")
    _sha256(contract_sha256, label="contract SHA-256")
    _require(isinstance(bridge_version, str) and 1 <= len(bridge_version) <= 64, "Telegram bridge version is invalid")
    _require(
        isinstance(audit_retention_days, int)
        and not isinstance(audit_retention_days, bool)
        and 1 <= audit_retention_days <= 365,
        "Telegram audit retention is invalid",
    )
    _gateway_socket(gateway_socket)
    _validate_features(features)
    _release(release.as_dict())
    context = EvidenceContext(
        customer_profile_id=customer_profile_id,
        bot_id=bot_id,
        identity_registry_sha256=identity_registry_sha256,
        contract_sha256=contract_sha256,
        release_tuple_sha256=release.tuple_sha256,
        features_sha256=features_sha256(features),
        audit_retention_days=audit_retention_days,
    )
    evidence = validate_evidence_directory(
        evidence_dir,
        context=context,
        voice_enabled=features["voice"],
        now=current,
    )
    _require(expiry <= evidence.expires_at, "Telegram activation cannot outlive its evidence")
    private_key = _private_key(private_key_path)
    public_key, public_sha256 = _load_public_key(public_key_path)
    supplied = public_key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    derived = private_key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    _require(supplied == derived, "Telegram activation private and public keys do not match")
    body = {
        "schema_version": 1,
        "status": "APPROVED_TELEGRAM_PRODUCTION",
        "product": PRODUCT,
        "customer_profile_id": customer_profile_id,
        "bot_id": bot_id,
        "identity_registry_sha256": identity_registry_sha256,
        "contract_sha256": contract_sha256,
        "bridge_version": bridge_version,
        "audit_retention_days": audit_retention_days,
        "gateway_socket": gateway_socket,
        "features": dict(features),
        "release": release.as_dict(),
        "evidence": evidence.receipt_sha256,
        "issued_at": current.isoformat().replace("+00:00", "Z"),
        "expires_at": expiry.isoformat().replace("+00:00", "Z"),
        "production_enabled": True,
    }
    root = {
        "body": body,
        "public_key_sha256": public_sha256,
        "signature_algorithm": "Ed25519",
        "signature_base64": base64.b64encode(private_key.sign(canonical_json(body))).decode("ascii"),
    }
    return _write_new(output, canonical_file(root), mode=0o600)
