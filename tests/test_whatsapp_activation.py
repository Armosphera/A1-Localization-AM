from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from a1_whatsapp_bridge.activation import (
    PRODUCT,
    PRODUCTION_EVIDENCE,
    REGISTRATION_EVIDENCE,
    ActivationError,
    ComponentReleaseBinding,
    EvidenceContext,
    ReleaseBinding,
    canonical_file,
    generate_keypair,
    issue_activation,
    load_activation,
    validate_evidence_directory,
)
from a1_whatsapp_bridge.registry import load_registry

from scripts import whatsapp_activation

BRIDGE_VERSION = "0.3.0"
CUSTOMER = "synthetic-customer"
WABA_ID = "12345678901"
PHONE_ID = "98765432101"
NOW = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def _owner_dir(path: Path) -> Path:
    path.mkdir()
    path.chmod(0o700)
    return path


def _owner_file(path: Path, payload: bytes) -> Path:
    path.write_bytes(payload)
    path.chmod(0o600)
    return path


def _registry(path: Path, *, retention_days: int = 7):
    registry_path = _owner_file(
        path,
        canonical_file(
            {
                "schema_version": 1,
                "channel": "whatsapp",
                "business_account_id": WABA_ID,
                "phone_number_id": PHONE_ID,
                "retention_days": retention_days,
                "identities": [
                    {
                        "wa_id": "37499123456",
                        "actor_id": 7,
                        "company_id": 3,
                        "role": "owner",
                        "locale": "hy_AM",
                        "enabled": True,
                    }
                ],
            }
        ),
    )
    return load_registry(registry_path)


def _gate_body(
    gate: str,
    status: str,
    *,
    context: EvidenceContext,
    source_artifact_sha256: str | None = None,
) -> dict[str, object]:
    return {
        "schema_version": 1,
        "gate": gate,
        "status": status,
        "scope": context.scope,
        "product": PRODUCT,
        "customer_profile_id": context.customer_profile_id,
        "business_account_id": context.business_account_id,
        "phone_number_id": context.phone_number_id,
        "identity_registry_sha256": context.identity_registry_sha256,
        "contract_sha256": context.contract_sha256,
        "release_tuple_sha256": context.release_tuple_sha256,
        "component_bundle_sha256": context.component_bundle_sha256,
        "retention_days": context.retention_days,
        "peer_uid": context.peer_uid,
        "gateway_socket": context.gateway_socket,
        "source_artifact_sha256": source_artifact_sha256
        or hashlib.sha256(f"source:{context.scope}:{gate}".encode()).hexdigest(),
        "issued_at": (NOW - dt.timedelta(hours=1)).isoformat().replace("+00:00", "Z"),
        "expires_at": (NOW + dt.timedelta(days=7)).isoformat().replace("+00:00", "Z"),
        "approved": True,
        "value_free": True,
    }


def _fixture(tmp_path: Path, *, scope: str = "production") -> dict[str, object]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    private = _owner_dir(tmp_path / "private")
    evidence = _owner_dir(tmp_path / "evidence")
    registry = _registry(private / "registry.json")
    release = ReleaseBinding(
        tuple_sha256="1" * 64,
        version="1.0.0-test",
        source_revision="2" * 40,
        source_manifest_sha256="3" * 64,
    )
    component = (
        ComponentReleaseBinding(
            bundle_sha256="4" * 64,
            component_version=BRIDGE_VERSION,
            source_revision="5" * 40,
            source_manifest_sha256="6" * 64,
            signed_tuple_sha256="7" * 64,
        )
        if scope == "production"
        else None
    )
    gateway = "/run/a1-suite-copilot/copilot.sock" if scope == "production" else None
    context = EvidenceContext(
        scope=scope,
        customer_profile_id=CUSTOMER,
        business_account_id=registry.business_account_id,
        phone_number_id=registry.phone_number_id,
        identity_registry_sha256=registry.sha256,
        contract_sha256="8" * 64,
        release_tuple_sha256=release.tuple_sha256,
        component_bundle_sha256=component.bundle_sha256 if component else None,
        retention_days=registry.retention_days,
        peer_uid=100,
        gateway_socket=gateway,
    )
    layout = PRODUCTION_EVIDENCE if scope == "production" else REGISTRATION_EVIDENCE
    for gate, (filename, status) in layout.items():
        _owner_file(evidence / filename, canonical_file(_gate_body(gate, status, context=context)))
    private_key = private / "activation-private.pem"
    public_key = private / "activation-public.pem"
    generate_keypair(private_key, public_key)
    receipt = private / "activation.json"
    return {
        "private": private,
        "evidence": evidence,
        "registry": registry,
        "release": release,
        "component": component,
        "gateway": gateway,
        "context": context,
        "private_key": private_key,
        "public_key": public_key,
        "receipt": receipt,
        "scope": scope,
    }


def _issue(fixture: dict[str, object], *, expires_at: dt.datetime = NOW + dt.timedelta(days=6)) -> Path:
    return issue_activation(
        output=fixture["receipt"],
        private_key_path=fixture["private_key"],
        public_key_path=fixture["public_key"],
        scope=fixture["scope"],
        registry=fixture["registry"],
        contract_sha256="8" * 64,
        bridge_version=BRIDGE_VERSION,
        customer_profile_id=CUSTOMER,
        peer_uid=100,
        gateway_socket=fixture["gateway"],
        release=fixture["release"],
        component_release=fixture["component"],
        evidence_dir=fixture["evidence"],
        issued_at=NOW,
        expires_at=expires_at,
    )


def _load(fixture: dict[str, object], **overrides):
    values = {
        "registry": fixture["registry"],
        "contract_sha256": "8" * 64,
        "bridge_version": BRIDGE_VERSION,
        "required_scope": fixture["scope"],
        "customer_profile_id": CUSTOMER,
        "release": fixture["release"],
        "evidence_dir": fixture["evidence"],
        "expected_peer_uid": 100,
        "gateway_socket": fixture["gateway"],
        "component_bundle_sha256": fixture["component"].bundle_sha256 if fixture["component"] else None,
        "expected_component_release": fixture["component"],
        "now": NOW,
    }
    values.update(overrides)
    return load_activation(fixture["receipt"], fixture["public_key"], **values)


def test_production_activation_binds_release_component_runtime_and_eleven_distinct_gates(tmp_path: Path):
    fixture = _fixture(tmp_path)
    _issue(fixture)
    activation = _load(fixture)
    body = json.loads(fixture["receipt"].read_text(encoding="utf-8"))["body"]
    assert activation.production_enabled is True
    assert activation.retention_days == 7
    assert activation.release == fixture["release"]
    assert activation.component_release == fixture["component"]
    assert len(body["evidence"]) == 11
    assert fixture["receipt"].stat().st_mode & 0o777 == 0o600


def test_registration_is_release_bound_but_cannot_start_production_or_bind_component(tmp_path: Path):
    fixture = _fixture(tmp_path, scope="registration")
    _issue(fixture)
    activation = _load(fixture)
    assert activation.production_enabled is False
    assert activation.component_release is None
    with pytest.raises(ActivationError, match="production activation"):
        _load(fixture, required_scope="production")
    with pytest.raises(ActivationError, match="cannot bind"):
        issue_activation(
            output=fixture["private"] / "bad.json",
            private_key_path=fixture["private_key"],
            public_key_path=fixture["public_key"],
            scope="registration",
            registry=fixture["registry"],
            contract_sha256="8" * 64,
            bridge_version=BRIDGE_VERSION,
            customer_profile_id=CUSTOMER,
            peer_uid=100,
            gateway_socket=None,
            release=fixture["release"],
            component_release=ComponentReleaseBinding(
                bundle_sha256="4" * 64,
                component_version=BRIDGE_VERSION,
                source_revision="5" * 40,
                source_manifest_sha256="6" * 64,
                signed_tuple_sha256="7" * 64,
            ),
            evidence_dir=fixture["evidence"],
            issued_at=NOW,
            expires_at=NOW + dt.timedelta(days=1),
        )


def test_owner_authorization_alone_cannot_replace_missing_technical_evidence(tmp_path: Path):
    fixture = _fixture(tmp_path)
    for path in fixture["evidence"].iterdir():
        if path.name != "owner-activation.json":
            path.unlink()
    with pytest.raises(ActivationError, match="missing or unsupported"):
        validate_evidence_directory(fixture["evidence"], context=fixture["context"], now=NOW)


def test_evidence_rejects_extra_file_reused_source_and_wrong_deployment_fact(tmp_path: Path):
    fixture = _fixture(tmp_path)
    _owner_file(fixture["evidence"] / "notes.txt", b"not admitted\n")
    with pytest.raises(ActivationError, match="missing or unsupported"):
        validate_evidence_directory(fixture["evidence"], context=fixture["context"], now=NOW)
    (fixture["evidence"] / "notes.txt").unlink()

    first = fixture["evidence"] / "backup-restore.json"
    duplicate = fixture["evidence"] / "component-release.json"
    source_hash = json.loads(first.read_text(encoding="utf-8"))["source_artifact_sha256"]
    value = json.loads(duplicate.read_text(encoding="utf-8"))
    value["source_artifact_sha256"] = source_hash
    _owner_file(duplicate, canonical_file(value))
    with pytest.raises(ActivationError, match="distinct source artifacts"):
        validate_evidence_directory(fixture["evidence"], context=fixture["context"], now=NOW)

    value["source_artifact_sha256"] = hashlib.sha256(b"replacement").hexdigest()
    value["retention_days"] = 8
    _owner_file(duplicate, canonical_file(value))
    with pytest.raises(ActivationError, match="another deployment"):
        validate_evidence_directory(fixture["evidence"], context=fixture["context"], now=NOW)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("customer_profile_id", "other-customer", "another customer"),
        ("expected_peer_uid", 101, "another customer"),
        ("gateway_socket", "/run/other/copilot.sock", "another gateway"),
        ("component_bundle_sha256", "9" * 64, "another component bundle"),
        (
            "release",
            ReleaseBinding(
                tuple_sha256="a" * 64,
                version="1.0.0-test",
                source_revision="2" * 40,
                source_manifest_sha256="3" * 64,
            ),
            "another A1 release",
        ),
    ],
)
def test_activation_rejects_customer_peer_gateway_component_and_release_drift(
    tmp_path: Path,
    field: str,
    value: object,
    message: str,
):
    fixture = _fixture(tmp_path)
    _issue(fixture)
    with pytest.raises(ActivationError, match=message):
        _load(fixture, **{field: value})


def test_activation_rejects_signature_tamper_and_outliving_evidence(tmp_path: Path):
    fixture = _fixture(tmp_path)
    with pytest.raises(ActivationError, match="cannot outlive"):
        _issue(fixture, expires_at=NOW + dt.timedelta(days=8))

    fixture = _fixture(tmp_path / "second")
    _issue(fixture)
    receipt = json.loads(fixture["receipt"].read_text(encoding="utf-8"))
    receipt["body"]["retention_days"] = 8
    _owner_file(fixture["receipt"], canonical_file(receipt))
    with pytest.raises(ActivationError, match="signature is invalid"):
        _load(fixture)


def test_activation_rejects_changed_registry_retention_without_rewriting_evidence(tmp_path: Path):
    fixture = _fixture(tmp_path)
    _issue(fixture)
    changed = _registry(fixture["private"] / "changed-registry.json", retention_days=8)
    with pytest.raises(ActivationError, match="another customer"):
        _load(fixture, registry=changed)


def test_component_release_rich_binding_must_match_even_when_bundle_hash_matches(tmp_path: Path):
    fixture = _fixture(tmp_path)
    _issue(fixture)
    changed = replace(fixture["component"], source_revision="a" * 40)
    with pytest.raises(ActivationError, match="another signed component release"):
        _load(fixture, expected_component_release=changed)


def test_component_binding_requires_semantically_valid_signed_release(monkeypatch, tmp_path: Path):
    arguments = argparse.Namespace(
        scope="production",
        component_bundle=tmp_path / "component.zip",
        distribution_root=tmp_path,
        component_policy=Path("data/governance/whatsapp_component_bundle_policy_v1.json"),
        bridge_version=BRIDGE_VERSION,
    )
    monkeypatch.setattr(
        whatsapp_activation,
        "validate_bundle",
        lambda *_args, **_kwargs: {
            "status": "PASS_COMPONENT_BUNDLE",
            "component": "a1_whatsapp_bridge",
            "component_version": BRIDGE_VERSION,
            "component_distribution_ready": False,
            "provider_enabled": False,
            "release_status": "unsigned_candidate",
        },
    )
    with pytest.raises(whatsapp_activation.IssueError, match="not an exact signed"):
        whatsapp_activation._component_binding(arguments)

    monkeypatch.setattr(
        whatsapp_activation,
        "validate_bundle",
        lambda *_args, **_kwargs: {
            "status": "PASS_COMPONENT_BUNDLE",
            "component": "a1_whatsapp_bridge",
            "component_version": BRIDGE_VERSION,
            "component_distribution_ready": True,
            "provider_enabled": False,
            "release_status": "signed_provider_disabled_release",
            "bundle_sha256": "4" * 64,
            "source_revision": "5" * 40,
            "source_manifest_sha256": "6" * 64,
            "signed_tuple_sha256": "7" * 64,
        },
    )
    assert whatsapp_activation._component_binding(arguments) == ComponentReleaseBinding(
        bundle_sha256="4" * 64,
        component_version=BRIDGE_VERSION,
        source_revision="5" * 40,
        source_manifest_sha256="6" * 64,
        signed_tuple_sha256="7" * 64,
    )


def test_systemd_preflight_rejects_boolean_bypass_and_emits_no_identifiers(monkeypatch, tmp_path: Path):
    private = _owner_dir(tmp_path / "private")
    for name in ("verify-token", "app-secret", "access-token"):
        _owner_file(private / name, (name + "-synthetic-value-0123456789\n").encode())
    environment = {
        "A1_WHATSAPP_RUNTIME_MODE": "production",
        "A1_WHATSAPP_ALLOW_DEVELOPMENT_RUNTIME": "false",
        "A1_WHATSAPP_PRODUCTION_ENABLED": "false",
        "A1_WHATSAPP_REVERSE_PROXY_UID": "100",
        "A1_WHATSAPP_REGISTRY": str(private / "registry.json"),
        "A1_WHATSAPP_CONTRACT": str(tmp_path / "contract.json"),
        "A1_WHATSAPP_RELEASE_TUPLE": str(tmp_path / "release.json"),
        "A1_WHATSAPP_RELEASE_PUBLIC_KEY": str(tmp_path / "release.pub"),
        "A1_WHATSAPP_COMPONENT_BUNDLE": str(tmp_path / "component.zip"),
        "A1_WHATSAPP_ACTIVATION": str(private / "activation.json"),
        "A1_WHATSAPP_ACTIVATION_PUBLIC_KEY": str(private / "activation.pub"),
        "A1_WHATSAPP_EVIDENCE_DIR": str(private / "evidence"),
        "A1_WHATSAPP_CUSTOMER_PROFILE_ID": CUSTOMER,
        "A1_COPILOT_GATEWAY_SOCKET": "/run/a1-suite-copilot/copilot.sock",
        "A1_WHATSAPP_VERIFY_TOKEN_FILE": str(private / "verify-token"),
        "A1_WHATSAPP_APP_SECRET_FILE": str(private / "app-secret"),
        "A1_WHATSAPP_ACCESS_TOKEN_FILE": str(private / "access-token"),
        "A1_WHATSAPP_DATABASE": str(tmp_path / "inbox.sqlite3"),
    }
    arguments = argparse.Namespace(scope="production", distribution_root=tmp_path, extracted_source=False)
    bypass = {**environment, "A1_WHATSAPP_PRODUCTION_ENABLED": "true"}
    with pytest.raises(whatsapp_activation.IssueError, match="not authoritative"):
        whatsapp_activation.validate_env(arguments, bypass)

    activation = SimpleNamespace(scope="production", receipt_sha256="a" * 64, production_enabled=True)
    binding = SimpleNamespace(registry=SimpleNamespace(identities={"hash-only": object()}))
    monkeypatch.setattr(whatsapp_activation, "_activation", lambda _runtime: (activation, binding))
    result = whatsapp_activation.validate_env(arguments, environment)
    assert result == {
        "status": "PASS_WHATSAPP_PRODUCTION_PREFLIGHT",
        "scope": "production",
        "identity_count": 1,
        "receipt_sha256": "a" * 64,
        "production_enabled": True,
        "identifiers_emitted": False,
        "secrets_emitted": False,
    }
    assert CUSTOMER not in json.dumps(result)
