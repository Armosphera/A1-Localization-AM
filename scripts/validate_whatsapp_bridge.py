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
COMPONENT_POLICY = Path("data/governance/whatsapp_component_bundle_policy_v1.json")
REQUIRED_FILES = (
    CONTRACT,
    RELEASE,
    COMPONENT_POLICY,
    Path("licenses/GPL-3.0-only.txt"),
    Path("licenses/LGPL-3.0-only.txt"),
    Path("release/a1-suite-successor-ed25519-public.pem"),
    Path("scripts/component_install.py"),
    Path("scripts/component_release.py"),
    Path("services/a1_agent/LICENSE.md"),
    Path("services/a1_whatsapp_bridge/LICENSE.md"),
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
    Path("tests/test_whatsapp_activation.py"),
    Path("tests/test_component_install.py"),
    Path("tests/test_component_release.py"),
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
    _require(version == "0.3.0", "WhatsApp bridge version is not the reviewed candidate")
    contract_path = root / CONTRACT
    contract = _json(contract_path)
    release = _yaml(root / RELEASE)
    component_policy_path = root / COMPONENT_POLICY
    component_policy = _json(component_policy_path)
    public_key_path = root / "release/a1-suite-successor-ed25519-public.pem"
    contract_sha256 = hashlib.sha256(contract_path.read_bytes()).hexdigest()
    component_policy_sha256 = hashlib.sha256(component_policy_path.read_bytes()).hexdigest()
    public_key_sha256 = hashlib.sha256(public_key_path.read_bytes()).hexdigest()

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
        and persistence.get("unsupported_message_and_sender_identifiers_hashed") is True
        and persistence.get("raw_webhook_body_persisted") is False
        and persistence.get("raw_body_memory_only_for_hmac_and_normalization") is True
        and persistence.get("reverse_proxy_request_body_disk_buffering_forbidden") is True
        and persistence.get("sqlite_secure_delete_required") is True,
        "privacy-minimized WhatsApp persistence is not required",
    )
    _require(
        persistence.get("sqlite_journal_mode") == "DELETE"
        and persistence.get("wal_shm_and_lingering_journal_sidecars_forbidden") is True
        and persistence.get("legacy_raw_webhook_migration")
        == "secure delete, table drop, and VACUUM before acceptance",
        "WhatsApp SQLite privacy boundary is incomplete",
    )
    _require(outbound.get("network_or_server_uncertainty_retried") is False, "uncertain sends must not retry")
    _require(outbound.get("uncertain_delivery_state") == "delivery_unknown", "uncertain state is not fail-closed")
    _require(
        outbound.get("signed_delivery_statuses_preserved_and_applied_monotonically") is True,
        "signed delivery statuses are not traceable",
    )
    activation = contract.get("activation_contract", {})
    _require(
        activation.get("receipt_schema_version") == 2
        and activation.get("maximum_validity_days") == 31
        and activation.get("owner_only_evidence_directory_mode") == "0700"
        and activation.get("owner_only_evidence_file_mode") == "0600"
        and activation.get("exact_signed_a1_release_required_for_all_scopes") is True
        and activation.get("exact_signed_component_bundle_required_for_production") is True
        and activation.get("exact_retention_days_required") is True
        and activation.get("exact_copilot_gateway_socket_required_for_production") is True
        and activation.get("direct_environment_enablement_boolean_authoritative") is False
        and activation.get("required_registration_evidence")
        == [
            "registration_window_authorization",
            "reverse_proxy_peer",
            "tls_reverse_proxy",
            "verify_token_store",
        ]
        and activation.get("required_production_evidence")
        == [
            "backup_restore",
            "component_release",
            "egress_policy",
            "native_linux_runtime",
            "owner_activation",
            "privacy_retention_review",
            "secret_store",
            "sender_allowlist_review",
            "sidecar_certification",
            "tls_reverse_proxy",
            "whatsapp_business_registration",
        ],
        "WhatsApp activation evidence and release boundary is incomplete",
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

    component_bundle = release.get("component_bundle", {})
    customer_holds = component_policy.get("customer_activation_holds")
    _require(
        component_policy.get("schema_version") == 1
        and component_policy.get("product") == "A1 Suite, built on Odoo Community 19"
        and component_policy.get("component") == "a1_whatsapp_bridge"
        and component_policy.get("component_version") == version
        and component_policy.get("artifact_kind") == "a1-optional-component-source-bundle",
        "WhatsApp component-bundle policy identity is invalid",
    )
    _require(
        isinstance(customer_holds, list)
        and customer_holds == sorted(customer_holds)
        and len(customer_holds) == len(set(customer_holds)),
        "WhatsApp customer activation holds are not exact",
    )
    _require(
        component_policy.get("installation")
        == {
            "candidate_install_forbidden_at_default_root": True,
            "default_root": "/opt/a1-suite/components/a1_whatsapp_bridge",
            "maximum_installed_releases": 8,
            "provider_activation_managed": False,
            "service_activation_managed": False,
            "state_schema_version": 1,
        },
        "WhatsApp component installation policy differs",
    )
    _require(
        component_policy.get("signing", {}).get("public_key_sha256") == public_key_sha256,
        "WhatsApp component signing trust root differs",
    )
    _require(
        component_bundle
        == {
            "schema_version": 1,
            "status": "deterministic_unsigned_candidate",
            "policy": str(COMPONENT_POLICY),
            "policy_sha256": component_policy_sha256,
            "independently_updatable": True,
            "exact_source_and_restore_supported": True,
            "atomic_install_and_rollback_supported": True,
            "cyclonedx_sbom_and_license_inventory_included": True,
            "signed_component_release_tuple_present": False,
            "component_distribution_ready": False,
            "provider_enabled": False,
            "production_runtime_enabled": False,
            "customer_activation_approved": False,
            "customer_activation_holds": customer_holds,
        },
        "WhatsApp component-bundle state is stale or over-claimed",
    )
    for license_record in component_policy.get("license_texts", []):
        license_path = root / license_record.get("path", "")
        _require(
            license_path.is_file()
            and not license_path.is_symlink()
            and hashlib.sha256(license_path.read_bytes()).hexdigest() == license_record.get("sha256"),
            f"WhatsApp component license text differs: {license_record.get('path')}",
        )
    for component in component_policy.get("component_licenses", []):
        source_path = root / component.get("source_path", "")
        expression = component.get("license_expression")
        _require(
            expression == "LGPL-3.0-only"
            and f"SPDX-License-Identifier: {expression}" in (source_path / "LICENSE.md").read_text(encoding="utf-8")
            and f"**License:** {expression}" in (source_path / "README.md").read_text(encoding="utf-8"),
            f"WhatsApp component source license differs: {component.get('name')}",
        )

    registration_unit = (root / "packaging/systemd/a1-suite-whatsapp-registration.service").read_text()
    webhook_unit = (root / "packaging/systemd/a1-suite-whatsapp-webhook.service").read_text()
    worker_unit = (root / "packaging/systemd/a1-suite-whatsapp-worker.service").read_text()
    for label, unit in (("registration", registration_unit), ("webhook", webhook_unit)):
        _require("RestrictAddressFamilies=AF_UNIX" in unit, f"{label} service is not AF_UNIX-only")
        _require("IPAddressDeny=any" in unit, f"{label} service is not network denied")
        _require("ProtectSystem=strict" in unit and "NoNewPrivileges=true" in unit, f"{label} hardening is incomplete")
        _require("\n[Install]\n" not in unit, f"{label} service must not be enableable by default")
        expected_scope = "registration" if label == "registration" else "production"
        _require(
            f"ExecStartPre=/usr/bin/python3 scripts/whatsapp_activation.py validate-env --scope {expected_scope} "
            "--distribution-root /opt/a1-suite/current --extracted-source" in unit,
            f"{label} service omits exact signed activation preflight",
        )
        _require(
            f"Environment=A1_WHATSAPP_RUNTIME_MODE={expected_scope}" in unit
            and "Environment=A1_WHATSAPP_ALLOW_DEVELOPMENT_RUNTIME=false" in unit
            and "Environment=A1_WHATSAPP_PRODUCTION_ENABLED=false" in unit,
            f"{label} service runtime boundary is incomplete",
        )
    _require("Type=oneshot" in worker_unit, "worker must be one-shot")
    _require("RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6" in worker_unit, "worker address families drifted")
    _require("\n[Install]\n" not in worker_unit, "worker must not be enableable by default")
    _require(
        "ExecStartPre=/usr/bin/python3 scripts/whatsapp_activation.py validate-env --scope production "
        "--distribution-root /opt/a1-suite/current --extracted-source" in worker_unit
        and "Environment=A1_WHATSAPP_RUNTIME_MODE=production" in worker_unit
        and "Environment=A1_WHATSAPP_ALLOW_DEVELOPMENT_RUNTIME=false" in worker_unit
        and "Environment=A1_WHATSAPP_PRODUCTION_ENABLED=false" in worker_unit,
        "worker omits the exact signed production preflight",
    )
    for unit in (registration_unit, webhook_unit, worker_unit):
        for required in (
            "--release-tuple ${A1_WHATSAPP_RELEASE_TUPLE}",
            "--evidence-dir ${A1_WHATSAPP_EVIDENCE_DIR}",
            "--customer-profile-id ${A1_WHATSAPP_CUSTOMER_PROFILE_ID}",
            "--peer-uid ${A1_WHATSAPP_REVERSE_PROXY_UID}",
        ):
            _require(required in unit, f"WhatsApp service omits exact activation input: {required}")
    for unit in (webhook_unit, worker_unit):
        _require(
            "--component-bundle ${A1_WHATSAPP_COMPONENT_BUNDLE}" in unit
            and "--gateway-socket ${A1_COPILOT_GATEWAY_SOCKET}" in unit,
            "WhatsApp production service omits component or gateway binding",
        )

    nginx = (root / "packaging/nginx/a1-suite-whatsapp.conf.example").read_text()
    _require("location = /whatsapp/webhook" in nginx, "Nginx webhook path is not exact")
    _require("unix:/run/a1-suite-whatsapp/webhook.sock" in nginx, "Nginx does not use the reviewed Unix socket")
    _require("client_max_body_size 256k" in nginx, "Nginx payload bound drifted")
    _require("client_body_buffer_size 256k" in nginx, "Nginx in-memory payload bound drifted")
    _require("client_body_in_file_only off" in nginx, "Nginx may persist request bodies")
    _require("client_body_in_single_buffer on" in nginx, "Nginx request body is not single-buffered")
    _require("proxy_request_buffering off" in nginx, "Nginx request-body buffering is enabled")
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
        "PRAGMA journal_mode = DELETE",
        "raw_body_retained",
        "legacy_vacuum_complete",
        "model_use_forbidden",
        "Ed25519PublicKey",
        "ComponentReleaseBinding",
        "release_binding_from_tuple",
        'GRAPH_API_VERSION = "v25.0"',
    ):
        _require(required in source, f"reviewed WhatsApp control is missing: {required}")
    for forbidden in ("0.0.0.0", "privacy_waived", "password_override", "APPROVED_PRODUCTION = True"):
        _require(forbidden not in source, f"forbidden WhatsApp shortcut found: {forbidden}")
    _require("CREATE TABLE IF NOT EXISTS raw_webhook" not in source, "raw webhook persistence was restored")
    _require("INSERT INTO raw_webhook" not in source, "raw webhook persistence was restored")
    _require("MemorySwapMax=0" in webhook_unit and "LimitCORE=0" in webhook_unit, "raw-body memory hardening is incomplete")
    cli = (root / "services/a1_whatsapp_bridge/a1_whatsapp_bridge/cli.py").read_text(encoding="utf-8")
    _require('"privacy": store.privacy_status()' in cli, "status omits the value-free privacy boundary")

    example = _json(root / "services/a1_whatsapp_bridge/identity-registry.example.json")
    identities = example.get("identities")
    _require(isinstance(identities, list) and identities, "identity example is missing")
    _require(all(item.get("enabled") is False for item in identities), "tracked sender example must be disabled")

    pyproject = (root / "pyproject.toml").read_text(encoding="utf-8")
    test_script = (root / "scripts/test.sh").read_text(encoding="utf-8")
    makefile = (root / "Makefile").read_text(encoding="utf-8")
    _require('"services/a1_whatsapp_bridge"' in pyproject, "pytest path omits the WhatsApp bridge")
    _require("tests/test_whatsapp_bridge.py" in test_script, "default test gate omits WhatsApp tests")
    _require("tests/test_whatsapp_activation.py" in test_script, "default test gate omits WhatsApp activation tests")
    _require("tests/test_component_install.py" in test_script, "default test gate omits component install tests")
    _require("tests/test_component_release.py" in test_script, "default test gate omits component release tests")
    _require(
        "tests/test_whatsapp_linux_certification.py" in test_script,
        "default test gate omits WhatsApp Linux tests",
    )
    _require("scripts/validate_whatsapp_bridge.py" in test_script, "default test gate omits WhatsApp validator")
    _require("scripts/validate_whatsapp_linux.py" in test_script, "default test gate omits WhatsApp Linux validator")
    _require("scripts/component_install.py" in test_script, "default test gate omits component installer syntax")
    _require("scripts/component_release.py" in test_script, "default test gate omits component release inspection")
    for target in (
        "whatsapp-component-initialize:",
        "whatsapp-component-status:",
        "whatsapp-component-install:",
        "whatsapp-component-install-candidate:",
        "whatsapp-component-rollback:",
        "whatsapp-component-rollback-candidate:",
    ):
        _require(target in makefile, f"operator Make target is missing: {target}")

    return {
        "component": "a1_whatsapp_bridge",
        "component_version": version,
        "component_bundle_status": "deterministic_unsigned_candidate",
        "component_policy_sha256": component_policy_sha256,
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
