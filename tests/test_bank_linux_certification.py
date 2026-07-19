"""Native-Linux packaging and evidence tests for the read-only bank connector."""

from __future__ import annotations

import copy
import hashlib
import json
import stat
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONNECTOR_ROOT = ROOT / "connectors/a1_bank_readonly"
CERT_ROOT = ROOT / "packaging/bank_linux_cert"

from a1_bank_readonly.errors import BankContractError  # noqa: E402
from a1_bank_readonly.linux_certification import (  # noqa: E402
    connector_tree_manifest,
    connector_tree_sha256,
    load_linux_certification_lock,
    parse_canonical_linux_json,
    validate_linux_matrix_receipt,
    validate_linux_runtime_receipt,
    write_linux_matrix_receipt,
)
from a1_bank_readonly.onboarding import canonical_json  # noqa: E402

from scripts.run_bank_linux_certification import (  # noqa: E402
    EXPECTED_ENTRYPOINT,
    prepare_minimal_build_context,
    validate_base_image_index,
    validate_container_inspection,
    validate_harness_files,
)
from scripts.validate_bank_linux import validate as validate_development_lock  # noqa: E402


def digest(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def locked() -> tuple[dict, str]:
    return load_linux_certification_lock(
        CERT_ROOT / "lock.json",
        CERT_ROOT / "lock.sha256",
        connector_root=CONNECTOR_ROOT,
    )


def runtime_receipt(lock: dict, architecture: str, certified_at: str) -> dict:
    return {
        "architecture": architecture,
        "certified_at": certified_at,
        "cffi_version": lock["python_packages"]["cffi"],
        "connector_tree_sha256": lock["connector_tree_sha256"],
        "connector_version": lock["connector_version"],
        "credential_material_loaded": False,
        "cryptography_version": lock["python_packages"]["cryptography"],
        "ed25519_self_test": True,
        "effective_gid": 10001,
        "effective_uid": 10001,
        "get_only_transport_packaged": True,
        "network_operation_attempted": False,
        "platform": "linux",
        "pointer_bits": 64,
        "private_data_emitted": False,
        "production_enabled": False,
        "provider_operation_attempted": False,
        "provider_tuple_signed": False,
        "pycparser_version": lock["python_packages"]["pycparser"],
        "python_implementation": "CPython",
        "python_version": lock["python_version"],
        "schema_version": 1,
        "source_write_capability_present": False,
        "status": "PASS_PROVIDER_OFF_NATIVE_LINUX_RUNTIME",
    }


def matrix_receipt(lock: dict, lock_sha256: str) -> dict:
    platforms = []
    for index, (platform_name, timestamp) in enumerate(
        (("linux/amd64", "2026-07-19T00:00:00Z"), ("linux/arm64", "2026-07-19T00:01:00Z")),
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
        "certified_at": "2026-07-19T00:02:00Z",
        "connector_tree_sha256": lock["connector_tree_sha256"],
        "credential_material_loaded": False,
        "lock_sha256": lock_sha256,
        "network_operation_attempted": False,
        "platforms": platforms,
        "private_data_emitted": False,
        "production_enabled": False,
        "provider_operation_attempted": False,
        "provider_tuple_signed": False,
        "schema_version": 1,
        "source_write_capability_present": False,
        "status": "PASS_PROVIDER_OFF_NATIVE_LINUX_MATRIX",
    }


def test_lock_binds_connector_harness_and_both_platforms():
    lock, lock_sha256 = locked()

    assert lock_sha256 == hashlib.sha256((CERT_ROOT / "lock.json").read_bytes()).hexdigest()
    assert lock["expected_platforms"] == ["linux/amd64", "linux/arm64"]
    assert lock["connector_tree_sha256"] == connector_tree_sha256(CONNECTOR_ROOT)
    assert lock["provider_tuple_signed"] is False
    assert lock["production_enabled"] is False
    validate_harness_files(lock=lock)


def test_public_development_lock_is_exact_and_retains_activation_holds():
    assert validate_development_lock() == []


def test_connector_manifest_is_minimal_and_excludes_private_material():
    manifest = connector_tree_manifest(CONNECTOR_ROOT)
    paths = {item["path"] for item in manifest}

    assert "VERSION" in paths
    assert "requirements.txt" in paths
    assert "a1_bank_readonly/linux_certification.py" in paths
    assert "README.md" not in paths
    assert not any("private" in path.casefold() or "secret" in path.casefold() for path in paths)


def test_minimal_context_contains_only_connector_and_certification_files(tmp_path):
    context = tmp_path / "context"
    prepare_minimal_build_context(context)
    actual = {path.relative_to(context).as_posix() for path in context.rglob("*") if path.is_file()}
    expected = {f"connectors/a1_bank_readonly/{item['path']}" for item in connector_tree_manifest(CONNECTOR_ROOT)}
    expected.update(
        {
            "packaging/bank_linux_cert/Dockerfile",
            "packaging/bank_linux_cert/lock.json",
            "packaging/bank_linux_cert/lock.sha256",
            "packaging/bank_linux_cert/requirements.lock",
        }
    )
    assert actual == expected


def test_runtime_and_matrix_receipts_validate_and_write_owner_only(tmp_path):
    lock, lock_sha256 = locked()
    receipt = matrix_receipt(lock, lock_sha256)
    validate_linux_matrix_receipt(receipt, lock=lock, lock_sha256=lock_sha256)
    evidence = tmp_path / "evidence"
    evidence.mkdir(mode=0o700)
    evidence.chmod(0o700)

    output = write_linux_matrix_receipt(evidence / "matrix.json", receipt, lock=lock, lock_sha256=lock_sha256)

    assert stat.S_IMODE(output.stat().st_mode) == 0o600
    assert parse_canonical_linux_json(output.read_bytes(), label="test receipt") == receipt


@pytest.mark.parametrize(
    "field",
    [
        "credential_material_loaded",
        "network_operation_attempted",
        "private_data_emitted",
        "production_enabled",
        "provider_operation_attempted",
        "provider_tuple_signed",
        "source_write_capability_present",
    ],
)
def test_matrix_rejects_provider_credential_network_write_or_production_overclaims(field):
    lock, lock_sha256 = locked()
    receipt = matrix_receipt(lock, lock_sha256)
    receipt[field] = True

    with pytest.raises(BankContractError, match="overclaims"):
        validate_linux_matrix_receipt(receipt, lock=lock, lock_sha256=lock_sha256)


def test_matrix_rejects_missing_platform_duplicate_image_and_bad_runtime_hash():
    lock, lock_sha256 = locked()
    receipt = matrix_receipt(lock, lock_sha256)
    candidate = copy.deepcopy(receipt)
    candidate["platforms"].pop()
    with pytest.raises(BankContractError, match="coverage"):
        validate_linux_matrix_receipt(candidate, lock=lock, lock_sha256=lock_sha256)

    candidate = copy.deepcopy(receipt)
    candidate["platforms"][1]["built_image_id"] = candidate["platforms"][0]["built_image_id"]
    with pytest.raises(BankContractError, match="distinct"):
        validate_linux_matrix_receipt(candidate, lock=lock, lock_sha256=lock_sha256)

    candidate = copy.deepcopy(receipt)
    candidate["platforms"][0]["runtime_receipt_sha256"] = "0" * 64
    with pytest.raises(BankContractError, match="bound"):
        validate_linux_matrix_receipt(candidate, lock=lock, lock_sha256=lock_sha256)


def test_runtime_rejects_root_credentials_network_and_write_capability():
    lock, _ = locked()
    receipt = runtime_receipt(lock, "amd64", "2026-07-19T00:00:00Z")
    for field, value in (
        ("effective_uid", 0),
        ("credential_material_loaded", True),
        ("network_operation_attempted", True),
        ("source_write_capability_present", True),
    ):
        candidate = copy.deepcopy(receipt)
        candidate[field] = value
        with pytest.raises(BankContractError):
            validate_linux_runtime_receipt(candidate, lock=lock)


def test_canonical_json_rejects_duplicate_noncanonical_and_oversize_payloads():
    with pytest.raises(BankContractError, match="duplicate"):
        parse_canonical_linux_json('{"a":1,"a":2}\n', label="duplicate")
    with pytest.raises(BankContractError, match="canonical"):
        parse_canonical_linux_json('{"b":2, "a":1}\n', label="noncanonical")
    with pytest.raises(BankContractError, match="size"):
        parse_canonical_linux_json(b"x" * (128 * 1024 + 1), label="oversize")


def test_receipt_writer_rejects_existing_world_visible_or_symlink_output(tmp_path):
    lock, lock_sha256 = locked()
    receipt = matrix_receipt(lock, lock_sha256)
    existing = tmp_path / "existing.json"
    existing.write_text("occupied", encoding="utf-8")
    with pytest.raises(BankContractError, match="owner-only"):
        write_linux_matrix_receipt(existing, receipt, lock=lock, lock_sha256=lock_sha256)

    target = tmp_path / "target.json"
    link = tmp_path / "link.json"
    link.symlink_to(target)
    with pytest.raises(BankContractError, match="owner-only"):
        write_linux_matrix_receipt(link, receipt, lock=lock, lock_sha256=lock_sha256)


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
    with pytest.raises(BankContractError, match="differ"):
        validate_base_image_index(json.dumps(payload), lock=lock)


def _container_fixture(lock: dict, lock_sha256: str) -> tuple[dict, dict]:
    tree_sha256 = lock["connector_tree_sha256"]
    image_id = "sha256:" + "a" * 64
    image = {
        "Architecture": "amd64",
        "Config": {
            "Labels": {
                "org.a1-suite.bank.certification-lock-sha256": lock_sha256,
                "org.a1-suite.bank.connector-tree-sha256": tree_sha256,
                "org.a1-suite.bank.provider-off": "true",
            },
            "User": "10001:10001",
        },
        "Id": image_id,
        "Os": "linux",
    }
    host = {
        "Binds": None,
        "CapDrop": ["ALL"],
        "Memory": 268435456,
        "Mounts": None,
        "NanoCpus": 1000000000,
        "NetworkMode": "none",
        "PidsLimit": 64,
        "PortBindings": {},
        "Privileged": False,
        "ReadonlyRootfs": True,
        "RestartPolicy": {"Name": "no"},
        "SecurityOpt": ["no-new-privileges"],
        "Tmpfs": {"/tmp": "rw,noexec,nosuid,nodev,size=16777216"},
    }
    container = {
        "Config": {
            "Entrypoint": EXPECTED_ENTRYPOINT,
            "Env": ["LANG=C.UTF-8", "PYTHONUNBUFFERED=1"],
            "User": "10001:10001",
        },
        "HostConfig": host,
        "Image": image_id,
        "Mounts": [],
        "NetworkSettings": {"Ports": {}},
        "State": {"ExitCode": 0},
    }
    return container, image


def test_container_inspection_enforces_no_network_nonroot_bounded_runtime():
    lock, lock_sha256 = locked()
    container, image = _container_fixture(lock, lock_sha256)
    assert validate_container_inspection(
        container,
        image,
        platform_name="linux/amd64",
        lock=lock,
        lock_sha256=lock_sha256,
        tree_sha256=lock["connector_tree_sha256"],
    ) == "sha256:" + "a" * 64

    weakened = copy.deepcopy(container)
    weakened["HostConfig"]["NetworkMode"] = "bridge"
    with pytest.raises(BankContractError, match="controls"):
        validate_container_inspection(
            weakened,
            image,
            platform_name="linux/amd64",
            lock=lock,
            lock_sha256=lock_sha256,
            tree_sha256=lock["connector_tree_sha256"],
        )


@pytest.mark.parametrize(
    "environment",
    [
        "A1_BANK_PROFILE=/run/secrets/profile",
        "AMERIABANK_TOKEN=secret",
        "BANK_API_KEY=secret",
        "OAUTH_CLIENT_ID=value",
        "TOKEN=value",
        "CLIENT_SECRET=value",
    ],
)
def test_container_inspection_rejects_provider_or_credential_environment(environment):
    lock, lock_sha256 = locked()
    container, image = _container_fixture(lock, lock_sha256)
    container["Config"]["Env"].append(environment)
    with pytest.raises(BankContractError, match="credential"):
        validate_container_inspection(
            container,
            image,
            platform_name="linux/amd64",
            lock=lock,
            lock_sha256=lock_sha256,
            tree_sha256=lock["connector_tree_sha256"],
        )


def test_dockerfile_and_context_policy_are_pinned_provider_off_and_hash_locked():
    dockerfile = (CERT_ROOT / "Dockerfile").read_text(encoding="utf-8")
    ignore = (CERT_ROOT / "Dockerfile.dockerignore").read_text(encoding="utf-8")
    requirements = (CERT_ROOT / "requirements.lock").read_text(encoding="utf-8")

    assert "--require-hashes" in dockerfile
    assert "USER 10001:10001" in dockerfile
    assert "CERTIFICATION_LOCK_SHA256" in dockerfile
    assert "CONNECTOR_TREE_SHA256" in dockerfile
    assert "provider-off" in dockerfile
    assert ignore.splitlines()[0] == "**"
    assert "private" not in ignore.casefold()
    assert requirements.count("--hash=sha256:") == 5
    for package in ("cffi==2.1.0", "cryptography==49.0.0", "pycparser==3.0"):
        assert package in requirements
