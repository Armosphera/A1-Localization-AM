from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
from pathlib import Path

import pytest
from a1_telegram_bridge.activation import (
    COMMON_EVIDENCE,
    PRODUCT,
    VOICE_EVIDENCE,
    ActivationError,
    EvidenceContext,
    ReleaseBinding,
    canonical_file,
    canonical_json,
    features_for_registry,
    features_sha256,
    generate_keypair,
    issue_activation,
    load_activation,
    registry_sha256,
    validate_contract,
    validate_evidence_directory,
)
from a1_telegram_bridge.registry import load_registry
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts import telegram_activation

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "data/governance/telegram_bridge_contract_v1.json"
BOT_ID = 123456789
TOKEN = f"{BOT_ID}:ABCDEFGHIJKLMNOPQRSTUVWXYZabcd"
NOW = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def _owner_dir(path: Path) -> Path:
    path.mkdir()
    path.chmod(0o700)
    return path


def _owner_file(path: Path, payload: bytes) -> Path:
    path.write_bytes(payload)
    path.chmod(0o600)
    return path


def _write_json(path: Path, value: object) -> Path:
    return _owner_file(path, canonical_file(value))


def _evidence_body(
    gate: str,
    status: str,
    *,
    context: EvidenceContext,
    issued_at: dt.datetime = NOW - dt.timedelta(hours=1),
    expires_at: dt.datetime = NOW + dt.timedelta(days=7),
) -> dict[str, object]:
    return {
        "schema_version": 1,
        "gate": gate,
        "status": status,
        "product": PRODUCT,
        "customer_profile_id": context.customer_profile_id,
        "bot_id": context.bot_id,
        "identity_registry_sha256": context.identity_registry_sha256,
        "contract_sha256": context.contract_sha256,
        "release_tuple_sha256": context.release_tuple_sha256,
        "features_sha256": context.features_sha256,
        "audit_retention_days": context.audit_retention_days,
        "source_artifact_sha256": hashlib.sha256(f"source:{gate}".encode()).hexdigest(),
        "issued_at": issued_at.isoformat().replace("+00:00", "Z"),
        "expires_at": expires_at.isoformat().replace("+00:00", "Z"),
        "approved": True,
        "value_free": True,
    }


def _fixture(tmp_path: Path, *, voice: bool = False) -> dict[str, object]:
    private = _owner_dir(tmp_path / "private")
    evidence_dir = _owner_dir(tmp_path / "evidence")
    registry = _write_json(
        private / "registry.json",
        [
            {
                "channel": "telegram",
                "chat_id": 420000001,
                "actor_id": 2,
                "company_id": 1,
                "role": "viewer",
                "locale": "hy_AM",
                "roles": [],
            }
        ],
    )
    identities = load_registry(registry)
    features = features_for_registry(identities, voice_enabled=voice)
    release = ReleaseBinding(
        tuple_sha256="1" * 64,
        version="1.0.0-test",
        source_revision="2" * 40,
        source_manifest_sha256="3" * 64,
    )
    contract_sha256 = validate_contract(CONTRACT, bridge_version="0.3.0")
    context = EvidenceContext(
        customer_profile_id="customer-am-001",
        bot_id=BOT_ID,
        identity_registry_sha256=registry_sha256(registry),
        contract_sha256=contract_sha256,
        release_tuple_sha256=release.tuple_sha256,
        features_sha256=features_sha256(features),
        audit_retention_days=30,
    )
    layout = {**COMMON_EVIDENCE, **(VOICE_EVIDENCE if voice else {})}
    for gate, (filename, status) in layout.items():
        _write_json(evidence_dir / filename, _evidence_body(gate, status, context=context))
    private_key = private / "activation-private.pem"
    public_key = private / "activation-public.pem"
    generate_keypair(private_key, public_key)
    return {
        "private": private,
        "evidence_dir": evidence_dir,
        "registry": registry,
        "identities": identities,
        "features": features,
        "release": release,
        "contract_sha256": contract_sha256,
        "context": context,
        "private_key": private_key,
        "public_key": public_key,
        "receipt": private / "activation.json",
    }


def _issue(fixture: dict[str, object], *, expires_at: dt.datetime = NOW + dt.timedelta(days=6)) -> Path:
    return issue_activation(
        output=fixture["receipt"],
        private_key_path=fixture["private_key"],
        public_key_path=fixture["public_key"],
        customer_profile_id="customer-am-001",
        bot_id=BOT_ID,
        identity_registry_sha256=registry_sha256(fixture["registry"]),
        contract_sha256=fixture["contract_sha256"],
        bridge_version="0.3.0",
        audit_retention_days=30,
        gateway_socket="/run/a1-suite-copilot/copilot.sock",
        features=fixture["features"],
        release=fixture["release"],
        evidence_dir=fixture["evidence_dir"],
        issued_at=NOW,
        expires_at=expires_at,
    )


def _load(fixture: dict[str, object], **overrides):
    values = {
        "customer_profile_id": "customer-am-001",
        "bot_id": BOT_ID,
        "identity_registry_sha256": registry_sha256(fixture["registry"]),
        "contract_sha256": fixture["contract_sha256"],
        "bridge_version": "0.3.0",
        "audit_retention_days": 30,
        "gateway_socket": "/run/a1-suite-copilot/copilot.sock",
        "features": fixture["features"],
        "release": fixture["release"],
        "evidence_dir": fixture["evidence_dir"],
        "now": NOW,
    }
    values.update(overrides)
    return load_activation(fixture["receipt"], fixture["public_key"], **values)


def _rewrite_gate(fixture: dict[str, object], gate: str, mutate) -> None:
    layout = {**COMMON_EVIDENCE, **VOICE_EVIDENCE}
    path = fixture["evidence_dir"] / layout[gate][0]
    value = json.loads(path.read_text(encoding="utf-8"))
    mutate(value)
    _write_json(path, value)


def test_text_only_activation_is_signed_and_bound_to_nine_distinct_gates(tmp_path: Path):
    fixture = _fixture(tmp_path)
    _issue(fixture)
    activation = _load(fixture)
    assert activation.production_enabled is True
    assert activation.features == {"reporting": False, "tasks": False, "voice": False}
    assert len(json.loads(fixture["receipt"].read_text(encoding="utf-8"))["body"]["evidence"]) == 9


def test_voice_activation_requires_both_additional_voice_gates(tmp_path: Path):
    fixture = _fixture(tmp_path, voice=True)
    _issue(fixture)
    assert _load(fixture).features["voice"] is True
    (fixture["evidence_dir"] / "voice-consent-review.json").unlink()
    with pytest.raises(ActivationError, match="missing or unsupported"):
        _load(fixture)


@pytest.mark.parametrize("extra", [True, False])
def test_evidence_inventory_rejects_extra_and_missing_files(tmp_path: Path, extra: bool):
    fixture = _fixture(tmp_path)
    if extra:
        _owner_file(fixture["evidence_dir"] / "notes.txt", b"not admitted\n")
    else:
        (fixture["evidence_dir"] / "rollback-test.json").unlink()
    with pytest.raises(ActivationError, match="missing or unsupported"):
        validate_evidence_directory(
            fixture["evidence_dir"],
            context=fixture["context"],
            voice_enabled=False,
            now=NOW,
        )


def test_evidence_rejects_reused_source_artifact_and_stale_gate(tmp_path: Path):
    fixture = _fixture(tmp_path)
    source_hash = json.loads(
        (fixture["evidence_dir"] / "bot-registration.json").read_text(encoding="utf-8")
    )["source_artifact_sha256"]
    _rewrite_gate(fixture, "rollback_test", lambda value: value.update(source_artifact_sha256=source_hash))
    with pytest.raises(ActivationError, match="distinct source artifacts"):
        validate_evidence_directory(
            fixture["evidence_dir"], context=fixture["context"], voice_enabled=False, now=NOW
        )
    _rewrite_gate(
        fixture,
        "rollback_test",
        lambda value: value.update(
            source_artifact_sha256=hashlib.sha256(b"replacement").hexdigest(),
            expires_at=(NOW - dt.timedelta(minutes=1)).isoformat().replace("+00:00", "Z"),
        ),
    )
    with pytest.raises(ActivationError, match="stale, unapproved"):
        validate_evidence_directory(
            fixture["evidence_dir"], context=fixture["context"], voice_enabled=False, now=NOW
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("customer_profile_id", "other-customer"),
        ("bot_id", BOT_ID + 1),
        ("identity_registry_sha256", "4" * 64),
        ("contract_sha256", "5" * 64),
        ("audit_retention_days", 31),
        ("gateway_socket", "/run/other/copilot.sock"),
        ("features", {"reporting": False, "tasks": False, "voice": True}),
        (
            "release",
            ReleaseBinding(
                tuple_sha256="6" * 64,
                version="1.0.0-test",
                source_revision="2" * 40,
                source_manifest_sha256="3" * 64,
            ),
        ),
    ],
)
def test_activation_rejects_customer_bot_registry_contract_runtime_feature_and_release_drift(
    tmp_path: Path, field: str, value: object
):
    fixture = _fixture(tmp_path)
    _issue(fixture)
    with pytest.raises(ActivationError, match="bound to another"):
        _load(fixture, **{field: value})


def test_activation_rejects_signature_tamper(tmp_path: Path):
    fixture = _fixture(tmp_path)
    _issue(fixture)
    value = json.loads(fixture["receipt"].read_text(encoding="utf-8"))
    value["body"]["bot_id"] += 1
    _write_json(fixture["receipt"], value)
    with pytest.raises(ActivationError, match="signature is invalid"):
        _load(fixture)


def test_evidence_rejects_unsafe_mode_and_symlink(tmp_path: Path):
    fixture = _fixture(tmp_path)
    registration = fixture["evidence_dir"] / "bot-registration.json"
    registration.chmod(0o644)
    with pytest.raises(ActivationError, match="owner-only"):
        validate_evidence_directory(
            fixture["evidence_dir"], context=fixture["context"], voice_enabled=False, now=NOW
        )
    registration.chmod(0o600)
    payload = registration.read_bytes()
    target = fixture["private"] / "linked.json"
    _owner_file(target, payload)
    registration.unlink()
    registration.symlink_to(target)
    with pytest.raises(ActivationError, match="cannot be opened"):
        validate_evidence_directory(
            fixture["evidence_dir"], context=fixture["context"], voice_enabled=False, now=NOW
        )


def test_activation_cannot_outlive_its_shortest_evidence(tmp_path: Path):
    fixture = _fixture(tmp_path)
    with pytest.raises(ActivationError, match="cannot outlive"):
        _issue(fixture, expires_at=NOW + dt.timedelta(days=8))


def test_activation_issuer_rejects_future_clock(tmp_path: Path):
    fixture = _fixture(tmp_path)
    with pytest.raises(ActivationError, match="current clock"):
        issue_activation(
            output=fixture["receipt"],
            private_key_path=fixture["private_key"],
            public_key_path=fixture["public_key"],
            customer_profile_id="customer-am-001",
            bot_id=BOT_ID,
            identity_registry_sha256=registry_sha256(fixture["registry"]),
            contract_sha256=fixture["contract_sha256"],
            bridge_version="0.3.0",
            audit_retention_days=30,
            gateway_socket="/run/a1-suite-copilot/copilot.sock",
            features=fixture["features"],
            release=fixture["release"],
            evidence_dir=fixture["evidence_dir"],
            issued_at=NOW + dt.timedelta(hours=1),
            expires_at=NOW + dt.timedelta(days=1),
        )


def test_verifier_rejects_gate_created_after_activation_signature_time(tmp_path: Path):
    fixture = _fixture(tmp_path)
    _issue(fixture)
    gate_path = fixture["evidence_dir"] / "rollback-test.json"
    gate = json.loads(gate_path.read_text(encoding="utf-8"))
    gate["issued_at"] = (NOW + dt.timedelta(minutes=1)).isoformat().replace("+00:00", "Z")
    _write_json(gate_path, gate)

    receipt = json.loads(fixture["receipt"].read_text(encoding="utf-8"))
    receipt["body"]["evidence"]["rollback_test"] = hashlib.sha256(gate_path.read_bytes()).hexdigest()
    private_payload = fixture["private_key"].read_bytes()
    private_key = serialization.load_pem_private_key(private_payload, password=None)
    assert isinstance(private_key, Ed25519PrivateKey)
    receipt["signature_base64"] = base64.b64encode(
        private_key.sign(canonical_json(receipt["body"]))
    ).decode("ascii")
    _write_json(fixture["receipt"], receipt)
    with pytest.raises(ActivationError, match="evidence binding differs"):
        _load(fixture, now=NOW + dt.timedelta(minutes=2))


def test_systemd_preflight_validates_exact_signed_activation_without_network(tmp_path: Path, monkeypatch):
    fixture = _fixture(tmp_path)
    _issue(fixture)
    token_file = _owner_file(fixture["private"] / "bot-token", f"{TOKEN}\n".encode())
    state_dir = _owner_dir(tmp_path / "state")
    audit_key = _owner_file(fixture["private"] / "audit.key", b"k" * 32)
    environment = {
        "A1_TELEGRAM_RUNTIME_MODE": "production",
        "A1_TELEGRAM_ALLOW_DEVELOPMENT_RUNTIME": "false",
        "A1_TELEGRAM_ALLOW_ENV_SECRETS_FOR_DEVELOPMENT": "false",
        "A1_TELEGRAM_PRODUCTION_ENABLED": "false",
        "A1_TELEGRAM_ACTIVATION_RECEIPT": str(fixture["receipt"]),
        "A1_TELEGRAM_ACTIVATION_PUBLIC_KEY": str(fixture["public_key"]),
        "A1_TELEGRAM_EVIDENCE_DIR": str(fixture["evidence_dir"]),
        "A1_TELEGRAM_CUSTOMER_PROFILE_ID": "customer-am-001",
        "A1_TELEGRAM_BOT_TOKEN_FILE": str(token_file),
        "A1_TELEGRAM_REGISTRY": str(fixture["registry"]),
        "A1_TELEGRAM_CONTRACT": str(CONTRACT),
        "A1_TELEGRAM_RELEASE_TUPLE": "/opt/a1-suite/current/release/a1-suite-release-tuple.json",
        "A1_TELEGRAM_RELEASE_PUBLIC_KEY": "/opt/a1-suite/current/release/public.pem",
        "A1_TELEGRAM_AUDIT_RETENTION_DAYS": "30",
        "A1_COPILOT_GATEWAY_SOCKET": "/run/a1-suite-copilot/copilot.sock",
        "A1_TELEGRAM_VOICE_ENABLED": "false",
        "A1_TELEGRAM_STATE_DIR": str(state_dir),
        "A1_TELEGRAM_AUDIT_KEY_FILE": str(audit_key),
    }
    monkeypatch.setattr(telegram_activation, "_release_binding", lambda _args, now=None: fixture["release"])
    args = telegram_activation.build_parser().parse_args(
        ["validate-env", "--distribution-root", str(ROOT)]
    )
    report = telegram_activation.validate_env(args, environment)
    assert report["status"] == "PASS_TELEGRAM_PRODUCTION_PREFLIGHT"
    assert report["identifiers_emitted"] is False
    assert report["secrets_emitted"] is False
    assert "customer_profile_id" not in report
    assert "bot_id" not in report


@pytest.mark.parametrize(
    "override",
    [
        {"A1_TELEGRAM_PRODUCTION_ENABLED": "true"},
        {"A1_TELEGRAM_ALLOW_DEVELOPMENT_RUNTIME": "true"},
        {"A1_TELEGRAM_ALLOW_ENV_SECRETS_FOR_DEVELOPMENT": "true"},
    ],
)
def test_systemd_preflight_rejects_boolean_or_development_bypasses(
    tmp_path: Path, monkeypatch, override: dict[str, str]
):
    fixture = _fixture(tmp_path)
    _issue(fixture)
    environment = {
        "A1_TELEGRAM_RUNTIME_MODE": "production",
        "A1_TELEGRAM_ALLOW_DEVELOPMENT_RUNTIME": "false",
        "A1_TELEGRAM_ALLOW_ENV_SECRETS_FOR_DEVELOPMENT": "false",
        "A1_TELEGRAM_PRODUCTION_ENABLED": "false",
    }
    environment.update(override)
    monkeypatch.setattr(telegram_activation, "_release_binding", lambda _args, now=None: fixture["release"])
    args = telegram_activation.build_parser().parse_args(["validate-env", "--distribution-root", str(ROOT)])
    with pytest.raises(telegram_activation.IssueError):
        telegram_activation.validate_env(args, environment)
