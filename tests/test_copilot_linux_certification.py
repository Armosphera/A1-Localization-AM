"""Native-Linux packaging and evidence tests for the A1 Copilot gateway."""

from __future__ import annotations

import copy
import hashlib
import json
import stat
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SERVICE_ROOT = ROOT / "services/a1_copilot_gateway"
CERT_ROOT = ROOT / "packaging/copilot_linux_cert"

from a1_copilot_gateway.canonical import digest  # noqa: E402
from a1_copilot_gateway.errors import ContractError  # noqa: E402
from a1_copilot_gateway.linux_certification import (  # noqa: E402
    load_linux_certification_lock,
    parse_canonical_linux_json,
    service_tree_manifest,
    service_tree_sha256,
    validate_linux_matrix_receipt,
    validate_linux_runtime_receipt,
    write_linux_matrix_receipt,
)

from scripts.run_copilot_linux_certification import (  # noqa: E402
    prepare_minimal_build_context,
    validate_base_image_index,
    validate_support_files,
)
from scripts.validate_copilot_linux import validate as validate_development_lock  # noqa: E402


def locked() -> tuple[dict, str]:
    return load_linux_certification_lock(
        CERT_ROOT / "lock.json",
        CERT_ROOT / "lock.sha256",
        service_root=SERVICE_ROOT,
    )


def runtime_receipt(lock: dict, architecture: str, certified_at: str) -> dict:
    return {
        "architecture": architecture,
        "armsoft_provider_configured": False,
        "certified_at": certified_at,
        "effective_gid": 10001,
        "effective_uid": 10001,
        "external_channels_enabled": False,
        "gateway_version": lock["gateway_version"],
        "legal_provider_configured": False,
        "model_off_self_test": True,
        "model_required": False,
        "model_used": False,
        "network_operation_attempted": False,
        "platform": "linux",
        "private_data_emitted": False,
        "production_enabled": False,
        "provider_operation_attempted": False,
        "provider_tuple_signed": False,
        "python_implementation": "CPython",
        "python_version": lock["python_version"],
        "schema_version": 1,
        "service_tree_sha256": lock["service_tree_sha256"],
        "status": "PASS_MODEL_OFF_NATIVE_LINUX_RUNTIME",
    }


def matrix_receipt(lock: dict, lock_sha256: str) -> dict:
    platforms = []
    for index, (platform_name, timestamp) in enumerate(
        (("linux/amd64", "2026-07-18T00:00:00Z"), ("linux/arm64", "2026-07-18T00:01:00Z")),
        start=1,
    ):
        runtime = runtime_receipt(lock, platform_name.split("/", 1)[1], timestamp)
        platforms.append(
            {
                "base_manifest_sha256": lock["platform_manifests"][platform_name],
                "built_image_id": f"sha256:{index:064x}",
                "container_controls": copy.deepcopy(lock["runtime_controls"]),
                "platform": platform_name,
                "runtime_receipt": runtime,
                "runtime_receipt_sha256": digest(runtime),
            }
        )
    return {
        "base_image": lock["base_image"],
        "base_image_index_sha256": lock["base_image_index_sha256"],
        "certification_version": lock["certification_version"],
        "certified_at": "2026-07-18T00:02:00Z",
        "lock_sha256": lock_sha256,
        "model_operation_attempted": False,
        "network_operation_attempted": False,
        "platforms": platforms,
        "private_data_emitted": False,
        "production_enabled": False,
        "provider_operation_attempted": False,
        "provider_tuple_signed": False,
        "schema_version": 1,
        "service_tree_sha256": lock["service_tree_sha256"],
        "status": "PASS_MODEL_OFF_NATIVE_LINUX_MATRIX",
    }


def test_lock_binds_service_deployment_harness_and_both_platforms():
    lock, lock_sha256 = locked()

    assert lock_sha256 == hashlib.sha256((CERT_ROOT / "lock.json").read_bytes()).hexdigest()
    assert lock["expected_platforms"] == ["linux/amd64", "linux/arm64"]
    assert lock["service_tree_sha256"] == service_tree_sha256(SERVICE_ROOT)
    assert lock["provider_tuple_signed"] is False
    assert lock["production_enabled"] is False
    validate_support_files(lock=lock)


def test_public_development_lock_is_exact_and_retains_activation_holds():
    assert validate_development_lock() == []


def test_service_manifest_is_minimal_and_launcher_mode_is_bound():
    manifest = service_tree_manifest(SERVICE_ROOT)
    paths = {item["path"] for item in manifest}

    assert "bin/a1-copilot-gateway" in paths
    assert "a1_copilot_gateway/linux_certification.py" in paths
    assert "README.md" not in paths
    assert not any("private" in path.casefold() or "secret" in path.casefold() for path in paths)
    assert next(item for item in manifest if item["path"] == "bin/a1-copilot-gateway")["mode"] == "0755"


def test_minimal_context_contains_only_runtime_and_certification_files(tmp_path):
    context = tmp_path / "context"
    prepare_minimal_build_context(context)
    actual = {path.relative_to(context).as_posix() for path in context.rglob("*") if path.is_file()}
    expected = {f"services/a1_copilot_gateway/{item['path']}" for item in service_tree_manifest(SERVICE_ROOT)}
    expected.update(
        {
            "packaging/copilot_linux_cert/Dockerfile",
            "packaging/copilot_linux_cert/lock.json",
            "packaging/copilot_linux_cert/lock.sha256",
        }
    )

    assert actual == expected


def test_runtime_and_matrix_receipts_validate_and_write_owner_only(tmp_path):
    lock, lock_sha256 = locked()
    receipt = matrix_receipt(lock, lock_sha256)
    for platform in receipt["platforms"]:
        validate_linux_runtime_receipt(platform["runtime_receipt"], lock=lock)
    validate_linux_matrix_receipt(receipt, lock=lock, lock_sha256=lock_sha256)
    evidence = tmp_path / "evidence"
    evidence.mkdir(mode=0o700)
    evidence.chmod(0o700)

    output = write_linux_matrix_receipt(
        evidence / "matrix.json",
        receipt,
        lock=lock,
        lock_sha256=lock_sha256,
    )

    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    assert parse_canonical_linux_json(output.read_bytes(), label="test receipt") == receipt


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("production_enabled", True),
        ("provider_tuple_signed", True),
        ("network_operation_attempted", True),
        ("model_operation_attempted", True),
    ],
)
def test_matrix_rejects_provider_production_network_or_model_overclaims(field, value):
    lock, lock_sha256 = locked()
    receipt = matrix_receipt(lock, lock_sha256)
    receipt[field] = value

    with pytest.raises(ContractError, match="overclaims"):
        validate_linux_matrix_receipt(receipt, lock=lock, lock_sha256=lock_sha256)


def test_runtime_rejects_provider_configuration_or_root_identity():
    lock, _ = locked()
    receipt = runtime_receipt(lock, "amd64", "2026-07-18T00:00:00Z")
    for field, value in (("legal_provider_configured", True), ("effective_uid", 0)):
        candidate = copy.deepcopy(receipt)
        candidate[field] = value
        with pytest.raises(ContractError):
            validate_linux_runtime_receipt(candidate, lock=lock)


def test_base_index_requires_exact_locked_platform_manifests():
    lock, _ = locked()
    payload = {
        "manifests": [
            {
                "digest": f"sha256:{lock['platform_manifests'][platform_name]}",
                "platform": {
                    "architecture": platform_name.split("/", 1)[1],
                    "os": "linux",
                    **({"variant": "v8"} if platform_name == "linux/arm64" else {}),
                },
            }
            for platform_name in lock["expected_platforms"]
        ]
    }

    validate_base_image_index(json.dumps(payload), lock=lock)
    payload["manifests"][0]["digest"] = "sha256:" + "0" * 64
    with pytest.raises(ContractError, match="differ"):
        validate_base_image_index(json.dumps(payload), lock=lock)


def test_systemd_profile_is_local_only_nonroot_and_fail_closed():
    unit = (ROOT / "packaging/systemd/a1-suite-copilot-gateway.service").read_text(encoding="utf-8")
    environment = (ROOT / "packaging/systemd/a1-suite-copilot-gateway.env.example").read_text(encoding="utf-8")

    for control in (
        "User=a1-copilot",
        "Group=a1-suite",
        "NoNewPrivileges=true",
        "ProtectSystem=strict",
        "RestrictAddressFamilies=AF_UNIX",
        "IPAddressDeny=any",
        "CapabilityBoundingSet=",
        "MemoryDenyWriteExecute=true",
        "ExecStartPre=/usr/bin/python3 scripts/copilot_activation.py validate-env",
    ):
        assert control in unit
    assert "A1_COPILOT_ENABLED_CHANNELS=odoo" in environment
    assert "A1_COPILOT_ALLOWED_COMPANY_IDS=\n" in environment
    assert "A1_COPILOT_PEER_UIDS=\n" in environment
    assert "A1_COPILOT_ACTIVATION_RECEIPT=\n" in environment
    assert "A1_COPILOT_RELEASE_PUBLIC_KEY=\n" in environment
    assert "A1_LEGAL_RAG_PRODUCTION_EVALUATION=\n" in environment
    assert not any(token in environment.casefold() for token in ("password=", "secret=", "token="))
