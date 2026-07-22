"""Native-Linux packaging and evidence tests for the WhatsApp bridge."""

from __future__ import annotations

import copy
import hashlib
import json
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BRIDGE_ROOT = ROOT / "services/a1_whatsapp_bridge"
AGENT_ROOT = ROOT / "services/a1_agent"
CERT_ROOT = ROOT / "packaging/whatsapp_linux_cert"
REQUIREMENTS = CERT_ROOT / "requirements.lock"

from a1_whatsapp_bridge.linux_certification import (  # noqa: E402
    LinuxCertificationError,
    _self_test,
    digest,
    load_linux_certification_lock,
    parse_canonical_linux_json,
    runtime_tree_manifest,
    runtime_tree_sha256,
    validate_linux_matrix_receipt,
    validate_linux_runtime_receipt,
    write_linux_matrix_receipt,
)

from scripts.run_whatsapp_linux_certification import (  # noqa: E402
    EXPECTED_ENTRYPOINT,
    prepare_minimal_build_context,
    validate_base_image_index,
    validate_container_inspection,
    validate_support_files,
)
from scripts.validate_whatsapp_linux import (  # noqa: E402
    EXPECTED_MATRIX_RECEIPT_SHA256,
)
from scripts.validate_whatsapp_linux import (  # noqa: E402
    validate as validate_development_lock,
)


def locked() -> tuple[dict, str]:
    return load_linux_certification_lock(
        CERT_ROOT / "lock.json",
        CERT_ROOT / "lock.sha256",
        bridge_root=BRIDGE_ROOT,
        agent_root=AGENT_ROOT,
        requirements_path=REQUIREMENTS,
    )


def runtime_receipt(lock: dict, architecture: str, certified_at: str) -> dict:
    return {
        "activation_signature_self_test": True,
        "agent_tree_sha256": lock["agent_tree_sha256"],
        "agent_version": lock["agent_version"],
        "architecture": architecture,
        "bridge_tree_sha256": lock["bridge_tree_sha256"],
        "bridge_version": lock["bridge_version"],
        "certified_at": certified_at,
        "credential_used": False,
        "customer_activation_present": False,
        "customer_data_used": False,
        "dependency_licenses": copy.deepcopy(lock["dependency_licenses"]),
        "dependency_versions": copy.deepcopy(lock["dependency_versions"]),
        "effective_gid": 10001,
        "effective_uid": 10001,
        "hmac_webhook_self_test": True,
        "model_off_worker_self_test": True,
        "model_operation_attempted": False,
        "network_operation_attempted": False,
        "platform": "linux",
        "private_data_emitted": False,
        "production_enabled": False,
        "provider_enabled": False,
        "provider_operation_attempted": False,
        "python_implementation": "CPython",
        "python_version": lock["python_version"],
        "runtime_tree_sha256": lock["runtime_tree_sha256"],
        "schema_version": 1,
        "sqlite_retention_self_test": True,
        "status": "PASS_MODEL_OFF_NATIVE_LINUX_RUNTIME",
    }


def matrix_receipt(lock: dict, lock_sha256: str) -> dict:
    platforms = []
    for index, (platform_name, timestamp) in enumerate(
        (("linux/amd64", "2026-07-21T00:00:00Z"), ("linux/arm64", "2026-07-21T00:01:00Z")),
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
        "build_network_used_for_pinned_inputs": True,
        "certification_version": lock["certification_version"],
        "certified_at": "2026-07-21T00:02:00Z",
        "credential_used": False,
        "customer_data_used": False,
        "lock_sha256": lock_sha256,
        "model_operation_attempted": False,
        "network_operation_attempted": False,
        "platforms": platforms,
        "private_data_emitted": False,
        "production_enabled": False,
        "provider_enabled": False,
        "provider_operation_attempted": False,
        "runtime_tree_sha256": lock["runtime_tree_sha256"],
        "schema_version": 1,
        "status": "PASS_MODEL_OFF_NATIVE_LINUX_MATRIX",
    }


def test_lock_binds_both_runtime_trees_dependencies_deployment_and_platforms():
    lock, lock_sha256 = locked()
    manifest = runtime_tree_manifest(BRIDGE_ROOT, AGENT_ROOT)

    assert lock_sha256 == hashlib.sha256((CERT_ROOT / "lock.json").read_bytes()).hexdigest()
    assert lock["expected_platforms"] == ["linux/amd64", "linux/arm64"]
    assert lock["runtime_tree_sha256"] == runtime_tree_sha256(BRIDGE_ROOT, AGENT_ROOT)
    assert lock["bridge_tree_sha256"] == digest(manifest["bridge"])
    assert lock["agent_tree_sha256"] == digest(manifest["agent"])
    assert lock["dependency_versions"] == {"cffi": "2.1.0", "cryptography": "49.0.0", "pycparser": "3.0"}
    assert lock["dependency_licenses"] == {
        "cffi": {"license_expression": "MIT-0", "license_files": ["LICENSE"]},
        "cryptography": {
            "license_expression": "Apache-2.0 OR BSD-3-Clause",
            "license_files": ["LICENSE", "LICENSE.APACHE", "LICENSE.BSD"],
        },
        "pycparser": {"license_expression": "BSD-3-Clause", "license_files": ["LICENSE"]},
    }
    assert lock["provider_enabled"] is False
    assert lock["production_enabled"] is False
    validate_support_files(lock=lock)


def test_public_release_is_exact_and_retains_customer_activation_holds():
    assert validate_development_lock() == []
    assert EXPECTED_MATRIX_RECEIPT_SHA256 == "b09315a239a5fbffff1f5556c072dd2c2eb5dfbb90dc8b46ec0d6b86183ad97d"


def test_static_validator_runs_as_a_standalone_documented_command():
    result = subprocess.run(
        [sys.executable, "scripts/validate_whatsapp_linux.py"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr or result.stdout
    assert result.stdout == "PASS: WhatsApp model-off native-Linux matrix is exact and customer activation remains held\n"


def test_runtime_self_test_uses_synthetic_model_off_pipeline(monkeypatch):
    for name in tuple(__import__("os").environ):
        if name.startswith(("A1_WHATSAPP_", "META_", "WHATSAPP_")):
            monkeypatch.delenv(name, raising=False)
    assert _self_test() == {
        "activation_signature_self_test": True,
        "hmac_webhook_self_test": True,
        "model_off_worker_self_test": True,
        "sqlite_retention_self_test": True,
    }


def test_minimal_context_contains_only_bound_runtime_and_certification_files(tmp_path):
    context = tmp_path / "context"
    prepare_minimal_build_context(context)
    actual = {path.relative_to(context).as_posix() for path in context.rglob("*") if path.is_file()}
    manifest = runtime_tree_manifest(BRIDGE_ROOT, AGENT_ROOT)
    expected = {f"services/a1_agent/{item['path']}" for item in manifest["agent"]}
    expected.update(f"services/a1_whatsapp_bridge/{item['path']}" for item in manifest["bridge"])
    expected.update(
        {
            f"packaging/whatsapp_linux_cert/{name}"
            for name in (
                "Dockerfile",
                "Dockerfile.dockerignore",
                "lock.json",
                "lock.sha256",
                "requirements.in",
                "requirements.lock",
            )
        }
    )
    assert actual == expected
    assert not any("private" in path.casefold() or "secret" in path.casefold() for path in actual)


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
    with pytest.raises(LinuxCertificationError, match="new file"):
        write_linux_matrix_receipt(output, receipt, lock=lock, lock_sha256=lock_sha256)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("production_enabled", True),
        ("provider_enabled", True),
        ("network_operation_attempted", True),
        ("model_operation_attempted", True),
        ("customer_data_used", True),
        ("build_network_used_for_pinned_inputs", False),
    ],
)
def test_matrix_rejects_provider_production_network_model_or_evidence_overclaims(field, value):
    lock, lock_sha256 = locked()
    receipt = matrix_receipt(lock, lock_sha256)
    receipt[field] = value
    with pytest.raises(LinuxCertificationError):
        validate_linux_matrix_receipt(receipt, lock=lock, lock_sha256=lock_sha256)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("customer_activation_present", True),
        ("credential_used", True),
        ("effective_uid", 0),
        ("dependency_versions", {"cryptography": "49.0.0"}),
        ("dependency_licenses", {"cryptography": {"license_expression": "Apache-2.0"}}),
        ("model_off_worker_self_test", False),
    ],
)
def test_runtime_rejects_customer_configuration_root_or_incomplete_self_test(field, value):
    lock, _ = locked()
    receipt = runtime_receipt(lock, "amd64", "2026-07-21T00:00:00Z")
    receipt[field] = value
    with pytest.raises(LinuxCertificationError):
        validate_linux_runtime_receipt(receipt, lock=lock)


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
    with pytest.raises(LinuxCertificationError, match="differ"):
        validate_base_image_index(json.dumps(payload), lock=lock)


def test_container_inspection_requires_network_none_no_mounts_and_exact_entrypoint():
    lock, lock_sha256 = locked()
    image_id = "sha256:" + "1" * 64
    image = {
        "Architecture": "amd64",
        "Config": {
            "Labels": {
                "org.a1-suite.whatsapp.certification-lock-sha256": lock_sha256,
                "org.a1-suite.whatsapp.runtime-tree-sha256": lock["runtime_tree_sha256"],
                "org.a1-suite.whatsapp.value-free": "true",
            },
            "User": "10001:10001",
        },
        "Id": image_id,
        "Os": "linux",
    }
    container = {
        "Config": {
            "Entrypoint": EXPECTED_ENTRYPOINT,
            "Env": ["LANG=C.UTF-8", "PYTHONPATH=/opt/a1/agent:/opt/a1/whatsapp"],
            "User": "10001:10001",
        },
        "HostConfig": {
            "Binds": None,
            "CapDrop": ["ALL"],
            "Memory": 268435456,
            "Mounts": [],
            "NanoCpus": 1000000000,
            "NetworkMode": "none",
            "PidsLimit": 64,
            "PortBindings": {},
            "Privileged": False,
            "ReadonlyRootfs": True,
            "RestartPolicy": {"Name": "no"},
            "SecurityOpt": ["no-new-privileges:true"],
            "Tmpfs": {"/tmp": "rw,noexec,nosuid,nodev,size=33554432"},
        },
        "Image": image_id,
        "Mounts": [],
        "NetworkSettings": {"Ports": {}},
        "State": {"ExitCode": 0},
    }
    assert validate_container_inspection(
        container,
        image,
        platform_name="linux/amd64",
        lock=lock,
        lock_sha256=lock_sha256,
    ) == image_id
    container["HostConfig"]["NetworkMode"] = "bridge"
    with pytest.raises(LinuxCertificationError, match="controls"):
        validate_container_inspection(
            container,
            image,
            platform_name="linux/amd64",
            lock=lock,
            lock_sha256=lock_sha256,
        )
