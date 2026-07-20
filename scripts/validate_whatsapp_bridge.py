#!/usr/bin/env python3
"""Fail-closed static validation for the optional WhatsApp bridge."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("data/governance/whatsapp_cloud_api_contract_v1.json")
RELEASE = Path("release/whatsapp_bridge_development.yml")
REQUIRED_FILES = (
    CONTRACT,
    RELEASE,
    Path("services/a1_whatsapp_bridge/VERSION"),
    Path("services/a1_whatsapp_bridge/README.md"),
    Path("services/a1_whatsapp_bridge/identity-registry.example.json"),
    Path("services/a1_whatsapp_bridge/whatsapp-bridge.env.example"),
    Path("services/a1_whatsapp_bridge/a1_whatsapp_bridge/activation.py"),
    Path("services/a1_whatsapp_bridge/a1_whatsapp_bridge/cli.py"),
    Path("services/a1_whatsapp_bridge/a1_whatsapp_bridge/contracts.py"),
    Path("services/a1_whatsapp_bridge/a1_whatsapp_bridge/registry.py"),
    Path("services/a1_whatsapp_bridge/a1_whatsapp_bridge/sender.py"),
    Path("services/a1_whatsapp_bridge/a1_whatsapp_bridge/server.py"),
    Path("services/a1_whatsapp_bridge/a1_whatsapp_bridge/store.py"),
    Path("services/a1_whatsapp_bridge/a1_whatsapp_bridge/strict.py"),
    Path("services/a1_whatsapp_bridge/a1_whatsapp_bridge/webhook.py"),
    Path("services/a1_whatsapp_bridge/a1_whatsapp_bridge/worker.py"),
    Path("packaging/systemd/a1-suite-whatsapp-registration.service"),
    Path("packaging/systemd/a1-suite-whatsapp-webhook.service"),
    Path("packaging/systemd/a1-suite-whatsapp-worker.service"),
    Path("packaging/systemd/a1-suite-whatsapp-worker.timer"),
    Path("packaging/nginx/a1-suite-whatsapp.conf.example"),
    Path("packaging/whatsapp_linux_cert/Dockerfile"),
    Path("packaging/whatsapp_linux_cert/Dockerfile.dockerignore"),
    Path("packaging/whatsapp_linux_cert/README.md"),
    Path("packaging/whatsapp_linux_cert/lock.json"),
    Path("packaging/whatsapp_linux_cert/lock.sha256"),
    Path("packaging/whatsapp_linux_cert/requirements.in"),
    Path("packaging/whatsapp_linux_cert/requirements.lock"),
    Path("docs/runbooks/whatsapp_cloud_api_onboarding.md"),
    Path("scripts/whatsapp_activation.py"),
    Path("scripts/run_whatsapp_linux_certification.py"),
    Path("scripts/validate_whatsapp_linux.py"),
    Path("tests/test_whatsapp_bridge.py"),
    Path("tests/test_whatsapp_linux_certification.py"),
)


class ValidationError(RuntimeError):
    """The tracked WhatsApp candidate violates its reviewed contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def _json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValidationError(f"invalid JSON: {path}") from exc
    _require(isinstance(value, dict), f"JSON root must be an object: {path}")
    return value


def _yaml(path: Path) -> dict[str, Any]:
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ValidationError(f"invalid YAML: {path}") from exc
    _require(isinstance(value, dict), f"YAML root must be an object: {path}")
    return value


def validate(root: Path = ROOT) -> dict[str, Any]:
    root = root.resolve()
    for relative in REQUIRED_FILES:
        path = root / relative
        _require(path.is_file() and not path.is_symlink(), f"required WhatsApp file is missing or linked: {relative}")

    version = (root / "services/a1_whatsapp_bridge/VERSION").read_text(encoding="ascii").strip()
    _require(version == "0.1.0", "WhatsApp bridge version is not the reviewed candidate")
    contract_path = root / CONTRACT
    contract = _json(contract_path)
    release = _yaml(root / RELEASE)
    contract_sha256 = hashlib.sha256(contract_path.read_bytes()).hexdigest()

    _require(contract.get("schema_version") == 1, "WhatsApp contract schema is unsupported")
    _require(contract.get("product") == "A1 Suite, built on Odoo Community 19", "product attribution is invalid")
    _require(contract.get("component_version") == version, "contract and component versions differ")
    _require(contract.get("status") == "development_candidate_provider_disabled", "contract over-claims status")
    provider = contract.get("provider_api", {})
    _require(provider.get("graph_api_origin") == "https://graph.facebook.com", "Graph API origin is not exact")
    _require(provider.get("graph_api_version") == "v25.0", "Graph API version is not pinned")
    _require(provider.get("send_path") == "/{phone_number_id}/messages", "send path is not exact")
    _require(provider.get("webhook_signature_algorithm") == "HMAC-SHA256", "webhook HMAC is not pinned")

    default = contract.get("default_posture", {})
    _require(default and all(value is False for value in default.values()), "tracked default posture must remain disabled")
    agent = contract.get("agent_contract", {})
    _require(agent.get("model_required") is False, "WhatsApp bridge must operate model-off")
    _require(agent.get("model_use_permitted") is False, "WhatsApp bridge must reject model use")
    outbound = contract.get("outbound_contract", {})
    persistence = contract.get("persistence_contract", {})
    _require(
        persistence.get("sender_and_recipient_plaintext_excluded_from_immutable_evidence") is True
        and persistence.get("sqlite_secure_delete_required") is True,
        "privacy-minimized WhatsApp persistence is not required",
    )
    _require(outbound.get("network_or_server_uncertainty_retried") is False, "uncertain sends must not retry")
    _require(outbound.get("uncertain_delivery_state") == "delivery_unknown", "uncertain state is not fail-closed")
    _require(
        outbound.get("signed_delivery_statuses_preserved_and_applied_monotonically") is True,
        "signed delivery statuses are not traceable",
    )

    _require(release.get("component_version") == version, "release and bridge versions differ")
    _require(release.get("status") == "development_candidate_provider_disabled", "release over-claims status")
    release_contract = release.get("contract", {})
    _require(release_contract.get("path") == str(CONTRACT), "release contract path is invalid")
    _require(release_contract.get("sha256") == contract_sha256, "release contract hash drifted")
    runtime = release.get("runtime", {})
    _require(runtime.get("public_tcp_listener") is False, "bridge may not open public TCP")
    _require(runtime.get("webhook_transport") == "local_unix_socket", "webhook must stay on Unix socket")
    _require(runtime.get("provider_enabled") is False, "provider must remain disabled in the tracked tree")
    _require(runtime.get("production_enabled") is False, "production must remain disabled in the tracked tree")
    linux = release.get("linux_certification", {})
    _require(linux.get("status") == "pass_model_off_native_linux_matrix", "Linux matrix status is missing")
    _require(linux.get("platforms") == ["linux/amd64", "linux/arm64"], "Linux matrix platforms are incomplete")
    _require(linux.get("runtime_network_operation_attempted") is False, "Linux runtime used networking")
    _require(linux.get("provider_enabled") is False, "Linux matrix must not enable the provider")
    _require(linux.get("production_enabled") is False, "Linux matrix must not enable production")
    _require(release.get("activation_gates", {}).get("all_currently_satisfied") is False, "activation cannot be pre-cleared")
    boundary = release.get("release_boundary", {})
    _require(boundary and all(value is False for value in boundary.values()), "release boundary must remain inactive")

    registration_unit = (root / "packaging/systemd/a1-suite-whatsapp-registration.service").read_text()
    webhook_unit = (root / "packaging/systemd/a1-suite-whatsapp-webhook.service").read_text()
    worker_unit = (root / "packaging/systemd/a1-suite-whatsapp-worker.service").read_text()
    for label, unit in (("registration", registration_unit), ("webhook", webhook_unit)):
        _require("RestrictAddressFamilies=AF_UNIX" in unit, f"{label} service is not AF_UNIX-only")
        _require("IPAddressDeny=any" in unit, f"{label} service is not network denied")
        _require("ProtectSystem=strict" in unit and "NoNewPrivileges=true" in unit, f"{label} hardening is incomplete")
        _require("\n[Install]\n" not in unit, f"{label} service must not be enableable by default")
    _require("Type=oneshot" in worker_unit, "worker must be one-shot")
    _require("RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6" in worker_unit, "worker address families drifted")
    _require("\n[Install]\n" not in worker_unit, "worker must not be enableable by default")

    nginx = (root / "packaging/nginx/a1-suite-whatsapp.conf.example").read_text()
    _require("location = /whatsapp/webhook" in nginx, "Nginx webhook path is not exact")
    _require("unix:/run/a1-suite-whatsapp/webhook.sock" in nginx, "Nginx does not use the reviewed Unix socket")
    _require("client_max_body_size 256k" in nginx, "Nginx payload bound drifted")
    _require("access_log off" in nginx, "Nginx must not log the webhook verification-token query")
    _require("X-Forwarded-For $remote_addr" in nginx, "Nginx must not trust a caller-supplied proxy chain")

    source = "\n".join(
        (root / f"services/a1_whatsapp_bridge/a1_whatsapp_bridge/{name}").read_text(encoding="utf-8")
        for name in ("activation.py", "sender.py", "server.py", "store.py", "webhook.py", "worker.py")
    )
    for required in (
        "X-Hub-Signature-256",
        "hmac.compare_digest",
        "SO_PEERCRED",
        "delivery_unknown",
        "delivery_status_applied",
        "PRAGMA secure_delete = ON",
        "model_use_forbidden",
        "Ed25519PublicKey",
        'GRAPH_API_VERSION = "v25.0"',
    ):
        _require(required in source, f"reviewed WhatsApp control is missing: {required}")
    for forbidden in ("0.0.0.0", "privacy_waived", "password_override", "APPROVED_PRODUCTION = True"):
        _require(forbidden not in source, f"forbidden WhatsApp shortcut found: {forbidden}")

    example = _json(root / "services/a1_whatsapp_bridge/identity-registry.example.json")
    identities = example.get("identities")
    _require(isinstance(identities, list) and identities, "identity example is missing")
    _require(all(item.get("enabled") is False for item in identities), "tracked sender example must be disabled")

    pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
    test_script = (root / "scripts/test.sh").read_text(encoding="utf-8")
    _require('"services/a1_whatsapp_bridge"' in pyproject, "pytest path omits the WhatsApp bridge")
    _require("tests/test_whatsapp_bridge.py" in test_script, "default test gate omits WhatsApp tests")
    _require(
        "tests/test_whatsapp_linux_certification.py" in test_script,
        "default test gate omits WhatsApp Linux tests",
    )
    _require("scripts/validate_whatsapp_bridge.py" in test_script, "default test gate omits WhatsApp validator")
    _require("scripts/validate_whatsapp_linux.py" in test_script, "default test gate omits WhatsApp Linux validator")

    return {
        "component": "a1_whatsapp_bridge",
        "component_version": version,
        "contract_sha256": contract_sha256,
        "provider_enabled": False,
        "production_enabled": False,
        "status": "PASS_DEVELOPMENT_CANDIDATE_DISABLED",
    }


def main() -> int:
    try:
        result = validate()
    except ValidationError as exc:
        print(f"WhatsApp bridge validation failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
